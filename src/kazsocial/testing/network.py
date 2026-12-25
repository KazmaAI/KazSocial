"""Check one public-network module against the contract."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from kazsocial.kernel.diagnostics import note, with_module
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.kernel.sql import module_sql
from kazsocial.modules.conversations.ports import (
    EventEffect,
    NetworkCapabilities,
    NetworkPort,
)
from kazsocial.testing.support import (
    adapter_subclasses,
    has_deletion_handler,
    interaction_kinds,
    port_method_problems,
    private_kind_inserts,
    shared_problems,
)

_DELETION_TRIGGER = re.compile(
    r"create\s+trigger\s+\w+\b[^;]*?\bon\s+conv_network_deletions\b",
    re.IGNORECASE | re.DOTALL,
)
#: The conversations module's function that installs both triggers. The proof
#: against a database then shows what they do.
_KEEP_COPY = re.compile(r"\bkazsocial_keep_copy\s*\(", re.IGNORECASE)
# "update of lifted_at" does not fire when a before trigger clears lifted_at
# and the statement only sets kind. Kind must be in the column list, or the
# trigger must fire for every column.
_COPY_TYPE = re.compile(
    r"\b(?:text|varchar|jsonb?|bytea|citext|bpchar|char|character|xml|hstore|tsvector)\b",
    re.IGNORECASE,
)
#: What can hold no content, by the deletion proof's own reading of the catalogue
#: (``kazsocial.testing.deletion``): the two ids, and a text column the table
#: itself limits to a list of literals.
_IDS = frozenset({"id", "external_id"})
_LITERAL = r"'(?:[^']|'')*'"
_CLOSED = (
    rf"check\s*\(\s*(\w+)\s*(?:=\s*{_LITERAL}|in\s*\(\s*{_LITERAL}(?:\s*,\s*{_LITERAL})*"
    r"\s*\))\s*\)"
)
_TABLE_CHECK = re.compile(rf"\s*(?:constraint\s+\w+\s+)?{_CLOSED}\s*", re.IGNORECASE)
_TEXT_COLUMN = re.compile(
    r"\s*(\w+)\s+(?:text|varchar|character\s+varying|citext|bpchar|char|character)\b"
    r"(?:\s*\(\s*\d+\s*\))?(?!\s*(?:\[|array\b))",
    re.IGNORECASE,
)
_TABLE = re.compile(r"create\s+table\s+(?:if\s+not\s+exists\s+)?\w+\s*\(", re.IGNORECASE)
_PIECE = re.compile(r"""'(?:[^']|'')*'|"(?:[^"]|"")*"|[(),]""")
#: A later statement may undo what the table said, so nothing is taken as closed.
_UNDOES = re.compile(r"\b(?:drop\s+(?:constraint|column)|alter\s+column)\b", re.IGNORECASE)
_UPDATE_OF = re.compile(
    r"\bupdate\s+of\s+(?P<cols>.*?)\bon\s+conv_network_deletions\b",
    re.IGNORECASE | re.DOTALL,
)


def _items(sql: str, start: int) -> tuple[list[str], int] | None:
    """A table's columns and constraints from *start*, and where its list ends."""
    depth, last, found = 1, start, []
    for piece in _PIECE.finditer(sql, start):
        mark = piece.group()
        if mark == "(":
            depth += 1
        elif mark == ")":
            depth -= 1
            if not depth:
                found.append(sql[last:piece.start()])
                return found, piece.start()
        elif mark == "," and depth == 1:
            found.append(sql[last:piece.start()])
            last = piece.end()
    return None


def _may_hold(items: list[str]) -> list[str]:
    """The items of one table that may still say it keeps content."""
    closed = {
        match.group(1).lower() for item in items
        if (match := _TABLE_CHECK.fullmatch(item)) is not None
    }
    kept: list[str] = []
    for item in items:
        words = item.split(maxsplit=1)
        if _TABLE_CHECK.fullmatch(item) or (words and words[0].lower() in _IDS):
            continue
        column = _TEXT_COLUMN.match(item)
        if column is not None:
            name = column.group(1).lower()
            inline = re.finditer(_CLOSED, item, re.IGNORECASE)
            if name in closed or any(found.group(1).lower() == name for found in inline):
                continue
        kept.append(item)
    return kept


def _keeps_copy(sql: str) -> bool:
    """Whether the migrations name a column that may hold a copy of content.

    Anything this cannot read as content-free counts as a copy.
    """
    if _UNDOES.search(sql):
        return bool(_COPY_TYPE.search(sql))
    out, at = [], 0
    while table := _TABLE.search(sql, at):
        read = _items(sql, table.end())
        if read is None:
            break
        out.append(sql[at:table.end()])
        out.append(",".join(_may_hold(read[0])))
        at = read[1]
    out.append(sql[at:])
    return bool(_COPY_TYPE.search("".join(out)))


def problems(module: ModuleInfo, installed: Sequence[ModuleInfo] | None = None) -> list[str]:
    """Problems in *module*. *installed* defaults to the built-in modules.

    The check covers the manifest, ids and prefixes, floors, titles in both
    languages, the NetworkPort signatures, tables and row security, the
    deletion handler, private kinds, records, imports and NotWired behaviour.
    """
    from kazsocial.kernel.loader import find_builtin
    from kazsocial.kernel.registry import RegistryKind, declarations

    installed = tuple(find_builtin() if installed is None else installed)
    out = shared_problems(module, installed)
    adapters = adapter_subclasses(module, NetworkPort)
    if not adapters:
        out.append(note("no_adapter_implements_networkport",
            f"{module.id}: no adapter implements NetworkPort"))
    for cls in adapters:
        out.extend(with_module(module.id, item) for item in port_method_problems(cls, NetworkPort))
        out.extend(_inbound_problems(module, installed, cls))
        if cls.open_stream is not NetworkPort.open_stream:
            from kazsocial.modules.conversations.ports import ReceivedInteraction
            from kazsocial.options.gates import _fixtures_of
            from kazsocial.testing.streams import stream_problems

            out.extend(stream_problems(
                module.id, cls, ReceivedInteraction, _fixtures_of(module.package), channel=False))
    sql = module_sql(module.path)
    if _keeps_copy(sql):
        if not has_deletion_handler(module):
            out.append(note("no_on_network_deletion", f"{module.id}: no on_network_deletion"))
        if not (_DELETION_TRIGGER.search(sql) or _KEEP_COPY.search(sql)):
            out.append(note("no_sql_trigger",
            f"{module.id}: no SQL trigger on conv_network_deletions"))
        for cols in _UPDATE_OF.findall(sql):
            if not re.search(r"\bkind\b", cols, re.IGNORECASE):
                out.append(note("does_not_fire_on_kind",
            f"{module.id}: deletion trigger does not fire on kind"))
                break
    declared, read_problems = declarations(module)
    out.extend(with_module(module.id, item) for item in read_problems)
    if not any(kind is RegistryKind.NETWORKS for kind, _item in declared):
        out.append(note("no_network_id", f"{module.id}: no network id"))
    if not any(kind is RegistryKind.FLOORS for kind, _item in declared):
        out.append(note("no_floors", f"{module.id}: no floors"))
    kinds = interaction_kinds(module)
    for kind in sorted(private_kind_inserts(module) - kinds):
        out.append(note("is_not_an_interaction_kind",
            f"{module.id}: private kind {kind} is not an interaction kind"))
    out.extend(_intake_problems(module))
    out.extend(_limit_problems(module))
    out.extend(_text_length_problems(module))
    out.extend(_uuid_problems(module, installed))
    from kazsocial.testing.binding import network_runtime_problems

    out.extend(network_runtime_problems(module, installed))
    return sorted(out)


_KIND = re.compile(r"[a-z0-9_]+(?:\.[a-z0-9_]+)+")


def _inbound_problems(
    module: ModuleInfo, installed: Sequence[ModuleInfo], cls: type,
) -> list[str]:
    """``EVENT_EFFECTS`` and ``UNBLOCKING_KINDS`` as the intake will read them.

    A report whose kind is an event is never stored as a message, so an event
    kind that is also an interaction kind would swallow messages.
    """
    shared = set()
    for other in installed:
        if other.id == "conversations":
            shared = interaction_kinds(other)
    messages = shared | interaction_kinds(module)
    out: list[str] = []
    effects = getattr(cls, "EVENT_EFFECTS", {})
    if not isinstance(effects, Mapping):
        out.append(note("event_effect", f"{module.id}: EVENT_EFFECTS is not a mapping"))
        effects = {}
    for kind, effect in effects.items():
        if not (
            isinstance(kind, str) and _KIND.fullmatch(kind) and kind not in messages
            and any(kind.startswith(prefix) for prefix in module.manifest.prefixes)
        ):
            why = (
                ", because it is also an interaction kind: a report of an event kind "
                "is never stored as a message" if kind in messages else ""
            )
            out.append(note("event_effect",
                f"{module.id}: EVENT_EFFECTS kind {kind!r} is not a valid event kind{why}"))
        elif not isinstance(effect, EventEffect):
            out.append(note("event_effect",
                f"{module.id}: EVENT_EFFECTS {kind} is not an EventEffect"))
    unblocking = getattr(cls, "UNBLOCKING_KINDS", frozenset())
    if isinstance(unblocking, str):
        out.append(note("unblocking_kind",
            f"{module.id}: UNBLOCKING_KINDS is one string, not a set of kinds"))
        unblocking = ()
    for kind in unblocking:
        if kind not in messages:
            out.append(note("unblocking_kind",
                f"{module.id}: UNBLOCKING_KINDS {kind!r} is not a declared interaction kind"))
    return out


_INTAKE = frozenset({"polling", "stream", "webhook"})
_INSERT = re.compile(
    r"insert\s+into\s+conv_private_kinds\b[^;]*;",
    re.IGNORECASE | re.DOTALL,
)
_UUID = re.compile(
    r"'([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})'",
    re.IGNORECASE,
)


def _intake_problems(module: ModuleInfo) -> list[str]:
    """A network module records intake as polling, stream, or webhook.

    ``capabilities().extras['intake']`` says the same word. The check calls
    capabilities even when the runtime would not.
    """
    if module.builtin:
        return []
    try:
        kinds = __import__(f"{module.package}.kinds", fromlist=["INTAKE"])
    except Exception:
        return [note("intake_must_be",
                 f"{module.id}: intake must be polling, stream, or webhook")]
    intake = getattr(kinds, "INTAKE", None)
    if intake not in _INTAKE:
        return [note("intake_must_be",
                 f"{module.id}: intake must be polling, stream, or webhook")]
    if intake == "polling":
        refused = _interval_problems(module)
        if refused:
            return refused
    got = _capabilities_intake(module)
    if got != intake:
        return [note("does_not_match_intake",
                 f"{module.id}: capabilities intake does not match INTAKE")]
    return []


def _interval_problems(module: ModuleInfo) -> list[str]:
    """``POLL_INTERVAL_S``, when an adapter declares one, is a number of seconds."""
    from kazsocial.modules.runtime.services.registry import PollIntervalError, poll_interval

    for cls in adapter_subclasses(module, NetworkPort):
        try:
            adapter = cls()
        except Exception:
            adapter = cls  # the class's own value is still read
        try:
            poll_interval(adapter)
        except PollIntervalError:
            return [note("poll_interval",
                     f"{module.id}: POLL_INTERVAL_S is not a number of seconds from 0 to 86400")]
    return []


def _text_length_problems(module: ModuleInfo) -> list[str]:
    """``text_length`` counts in the units of ``max_text_length``.

    The port's own method is the default: UTF-16 code units, as the desk
    counts. A platform that sets nothing keeps that count.
    """
    import inspect

    from kazsocial.modules.conversations.ports import NetworkPort

    method = getattr(NetworkPort, "text_length", None)
    if not inspect.iscoroutinefunction(method):
        return [note("text_length", f"{module.id}: NetworkPort.text_length is missing")]
    source = inspect.getsource(method)
    if "utf16_units" not in source:
        return [note(
            "text_length",
            f"{module.id}: text_length does not count UTF-16 units by default",
        )]
    return []


def _limit_problems(module: ModuleInfo) -> list[str]:
    """``CONTENT_MAX_AGE``, when an adapter declares one, is a positive timedelta."""
    from kazsocial.modules.runtime.services.registry import content_max_age

    for cls in adapter_subclasses(module, NetworkPort):
        try:
            content_max_age(cls)
        except ConfigError:
            return [note("content_max_age",
                     f"{module.id}: CONTENT_MAX_AGE is not a positive timedelta")]
    return []


def _capabilities_intake(module: ModuleInfo) -> object:
    import asyncio

    adapters = adapter_subclasses(module, NetworkPort)
    if not adapters:
        return None
    try:
        inst = adapters[0]()
    except Exception:
        return None
    loop = asyncio.new_event_loop()
    try:
        result = inst.capabilities(None, None)
        if asyncio.iscoroutine(result) or asyncio.isfuture(result):
            result = loop.run_until_complete(result)
    except Exception:
        return None
    finally:
        loop.close()
    if not isinstance(result, NetworkCapabilities):
        return None
    return result.extras.get("intake")


def _private_uuids(module: ModuleInfo) -> set[str]:
    found: set[str] = set()
    for insert in _INSERT.finditer(module_sql(module.path)):
        found.update(item.lower() for item in _UUID.findall(insert.group(0)))
    return found


def _uuid_problems(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    """A private-kind uuid belongs to one module."""
    own = _private_uuids(module)
    out: list[str] = []
    for other in installed:
        if other.id == module.id:
            continue
        for item in sorted(own & _private_uuids(other)):
            out.append(note("private_kind_uuid",
            f"{module.id}: private kind uuid {item} is already used by {other.id}"))
    return out
