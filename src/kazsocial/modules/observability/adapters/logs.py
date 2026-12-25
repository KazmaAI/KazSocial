"""Where log records go: one masked line each, written beside the work, never in its way."""

from __future__ import annotations

import asyncio
import contextvars
import json
import logging
import os
import queue
import sys
import threading
import time
import traceback
from datetime import datetime, timezone

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import KazSocialError
from kazsocial.modules.observability.masking import mask_text, mask_value
from kazsocial.modules.observability.ports import LoggingPort

#: The organisation, workspace and trace of the work being done now.
_FIELDS: contextvars.ContextVar[dict[str, str]] = contextvars.ContextVar("kazsocial_log", default={})
_STANDARD = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}
_WAITING = 10_000


def _said(record: logging.LogRecord) -> str:
    """The record's words. A library's own strings may hold anything, so they are not kept."""
    ours = record.name.split(".")[0] == "kazsocial"
    args = record.args if isinstance(record.args, tuple) else ((record.args,) if record.args else ())
    if not ours and not args:
        return "(library message withheld)"

    def safe(arg: object) -> object:
        if isinstance(arg, (bool, int, float)) or arg is None:
            return arg
        return mask_text(str(arg)) if ours else "***"

    try:
        text = str(record.msg)
        if args:
            text = text % (safe(record.args) if not isinstance(record.args, tuple)
                           else tuple(safe(a) for a in args))
    except Exception:  # noqa: BLE001 - a template that does not fit its arguments
        text = str(record.msg)
    return mask_text(text)[:2000]


def _failure(info) -> str:
    """The kind of each failure and where it passed; never its message or a line of source."""
    kind, value, trace = info
    parts = [kind.__name__]
    if isinstance(value, KazSocialError):
        parts.append(mask_text(getattr(value, "safe_message", "")))
    cause = value.__cause__ or value.__context__ if value is not None else None
    if cause is not None:
        parts.append(f"caused by {type(cause).__name__}")
    parts += [f"at {os.path.basename(f.filename)}:{f.lineno} {f.name}"
              for f in traceback.extract_tb(trace, limit=-8)]
    return " ".join(p for p in parts if p)


def _fields(record: logging.LogRecord) -> dict[str, object]:
    out: dict[str, object] = {
        "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
        "level": record.levelname, "logger": record.name, "message": _said(record),
    }
    out.update(_FIELDS.get())
    for key, value in vars(record).items():
        if key not in _STANDARD:
            out[key] = mask_value(value, key)
    if record.exc_info and record.exc_info[0] is not None:
        out["error"] = _failure(record.exc_info)
    return out


class _Handler(logging.Handler):
    """Formats where the record is made, and hands the line to one writing thread.

    A full queue drops the line, and a stream that fails loses it: neither stops the work.
    """

    def __init__(self, stream, line) -> None:
        super().__init__()
        self.stream = stream
        self.line = line
        self.dropped = 0
        self.waiting: queue.Queue = queue.Queue(_WAITING)
        self.writer = threading.Thread(target=self._write, name="kazsocial-log", daemon=True)
        self.writer.start()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.waiting.put_nowait(self.line(_fields(record)))
        except Exception:  # noqa: BLE001 - full, or a record that cannot be written
            self.dropped += 1

    def _write(self) -> None:
        while True:
            line = self.waiting.get()
            try:
                if line is None:
                    return
                self.stream.write(line + "\n")
                self.stream.flush()
            except Exception:  # noqa: BLE001 - a full disk or a closed pipe
                self.dropped += 1
            finally:
                self.waiting.task_done()


class _Logging:
    """The process's one handler. ``config["stream"]`` is where lines go; stderr without it."""

    _handler: _Handler | None = None
    _before: tuple = ()

    def _line(self, fields: dict) -> str:
        raise NotImplementedError

    async def install(self, *, level: str = "INFO", service: str = "kazsocial") -> None:
        self.close()
        handler = _Handler(self.config.get("stream") or sys.stderr,
                           lambda fields: self._line({**fields, "service": service}))
        root = logging.getLogger()
        self._before = (list(root.handlers), root.level)
        root.handlers = [handler]
        root.setLevel(level)
        for other in list(logging.Logger.manager.loggerDict.values()):
            if isinstance(other, logging.Logger):  # a library's own handler would not mask
                other.handlers, other.propagate = [], True
        logging.lastResort = None
        self._handler = handler

    async def bind(self, ctx: Context) -> dict[str, str]:
        fields = {"tenant_id": str(ctx.tenant_id), "trace_id": mask_text(ctx.trace_id)}
        if ctx.workspace_id is not None:
            fields["workspace_id"] = str(ctx.workspace_id)
        _FIELDS.set(fields)
        return fields

    async def flush(self) -> None:
        handler, until = self._handler, time.monotonic() + 2
        while handler is not None and handler.waiting.unfinished_tasks and time.monotonic() < until:
            await asyncio.sleep(0.01)

    def close(self) -> None:
        """Take the handler away and put back what was there."""
        handler, self._handler = self._handler, None
        if handler is None:
            return
        root = logging.getLogger()
        root.handlers, level = list(self._before[0]), self._before[1]
        root.setLevel(level)
        try:
            handler.waiting.put_nowait(None)
        except queue.Full:
            return  # the daemon thread ends with the process
        handler.writer.join(1)


class JsonLogging(_Logging, Adapter, LoggingPort):
    """One JSON object a line."""

    option_id = "observability.logs.json"

    def _line(self, fields: dict) -> str:
        return json.dumps(fields, ensure_ascii=False, default=str)


class TextLogging(_Logging, Adapter, LoggingPort):
    """One line of text a record."""

    option_id = "observability.logs.text"

    def _line(self, fields: dict) -> str:
        head = " ".join(str(fields.pop(k)) for k in ("time", "level", "logger", "message"))
        return " ".join([head, *(f"{k}={v}" for k, v in fields.items())])


class OtlpLogging(Adapter, LoggingPort):
    """Logs sent over OTLP. Stub: every method raises NotWired."""

    option_id = "observability.logs.otlp"

    async def install(self, *, level: str = "INFO", service: str = "kazsocial") -> None:
        self._not_wired()

    async def bind(self, ctx: Context) -> dict[str, str]:
        self._not_wired()

    async def flush(self) -> None:
        self._not_wired()
