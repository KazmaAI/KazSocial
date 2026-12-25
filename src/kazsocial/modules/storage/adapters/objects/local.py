"""Objects on the local file system, for one machine."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import tempfile
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError, RefusedBeforeEffect
from kazsocial.modules.storage.ports import ObjectInfo, ObjectStorePort, PutOptions

_MAX_BYTES = 100 * 1024 * 1024
_MAX_KEY = 1024
_CHUNK = 64 * 1024


def _refused(en: str, ar: str, reason: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(f"{en} {ar}", reason=reason)


class LocalObjectStore(Adapter, ObjectStorePort):
    """Local file system: ``config["folder"]``, and ``max_bytes`` (100 MB by default).

    One folder per organisation. A file is named by a digest of its key, so no
    path ever comes from outside; the key itself is kept in a record beside it,
    with the retention and hold. Writes go to a temporary file and are moved
    into place. A deletion removes both files.
    """

    option_id = "objects.local"

    # -- paths ---------------------------------------------------------------

    def _folder(self, ctx: Context) -> Path:
        root = self.config.get("folder")
        if not root:
            raise ConfigError("No folder is configured for files. لم يُضبط مجلد الملفات.")
        return Path(str(root)) / UUID(str(ctx.tenant_id)).hex

    def _paths(self, ctx: Context, key: str) -> tuple[Path, Path]:
        if not isinstance(key, str) or not key or len(key) > _MAX_KEY:
            raise _refused("That file name is not valid.", "اسم الملف غير صالح.", "object_key")
        name = hashlib.sha256(key.encode()).hexdigest()
        folder = self._folder(ctx)
        return folder / name, folder / f"{name}.json"

    def _limit(self) -> int:
        return int(self.config.get("max_bytes") or _MAX_BYTES)

    def _too_large(self) -> RefusedBeforeEffect:
        return _refused("The file is too large.", "الملف أكبر من المسموح.", "object_size")

    # -- records -------------------------------------------------------------

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".new-")
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, path)
        finally:
            Path(temporary).unlink(missing_ok=True)

    @staticmethod
    def _record(meta: Path) -> dict | None:
        try:
            return json.loads(meta.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None

    @staticmethod
    def _info(record: dict) -> ObjectInfo:
        until = record.get("retain_until")
        return ObjectInfo(
            key=record["key"], size_bytes=record["size"], content_type=record["content_type"],
            sha256=record["sha256"], etag=record["sha256"],
            modified_at=datetime.fromisoformat(record["modified_at"]),
            retain_until=datetime.fromisoformat(until) if until else None,
            legal_hold=record.get("legal_hold", False), metadata=record.get("metadata", {}),
        )

    def _keep_protected(self, record: dict | None) -> None:
        if record is None:
            return
        until = record.get("retain_until")
        if record.get("legal_hold") or (
            until and datetime.fromisoformat(until) > datetime.now(timezone.utc)
        ):
            raise _refused(
                "The file is under retention or a hold.", "الملف تحت الاحتفاظ أو الحجز.",
                "object_held")

    def _put(self, ctx: Context, key: str, data: bytes, options: PutOptions | None) -> ObjectInfo:
        path, meta = self._paths(ctx, key)
        if len(data) > self._limit():
            raise self._too_large()
        self._keep_protected(self._record(meta))
        options = options or PutOptions()
        until = options.retain_until
        record = {
            "key": key, "size": len(data), "content_type": options.content_type,
            "sha256": hashlib.sha256(data).hexdigest(),
            "modified_at": datetime.now(timezone.utc).isoformat(),
            "retain_until": until.isoformat() if until else None,
            "legal_hold": False, "metadata": dict(options.metadata),
        }
        # The record first: a file left by a crash is then still found and deleted.
        self._write(meta, json.dumps(record).encode())
        self._write(path, data)
        return self._info(record)

    def _head(self, ctx: Context, key: str) -> ObjectInfo | None:
        path, meta = self._paths(ctx, key)
        record = self._record(meta)
        return None if record is None or not path.is_file() else self._info(record)

    def _get(self, ctx: Context, key: str) -> bytes:
        path, meta = self._paths(ctx, key)
        record = self._record(meta)
        if record is None or not path.is_file():
            raise _refused("There is no such file.", "لا يوجد هذا الملف.", "no_object")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != record["sha256"]:
            raise _refused("The file is damaged.", "الملف تالف.", "object_damaged")
        return data

    def _list(self, ctx: Context, prefix: str) -> list[dict]:
        folder = self._folder(ctx)
        if not folder.is_dir():
            return []
        records = (self._record(meta) for meta in folder.glob("*.json"))
        return sorted(
            (r for r in records if r is not None and r["key"].startswith(prefix)),
            key=lambda r: r["key"],
        )

    def _delete(self, ctx: Context, key: str) -> bool:
        path, meta = self._paths(ctx, key)
        record = self._record(meta)
        self._keep_protected(record)
        path.unlink(missing_ok=True)
        meta.unlink(missing_ok=True)
        return record is not None

    def _delete_prefix(self, ctx: Context, prefix: str) -> int:
        records = self._list(ctx, prefix)
        # All or nothing where something is held.
        for record in records:
            self._keep_protected(record)
        return sum(self._delete(ctx, record["key"]) for record in records)

    def _retain(self, ctx: Context, key: str, until: datetime | None, hold: bool) -> None:
        _, meta = self._paths(ctx, key)
        record = self._record(meta)
        if record is None:
            raise _refused("There is no such file.", "لا يوجد هذا الملف.", "no_object")
        record["retain_until"] = until.isoformat() if until else None
        record["legal_hold"] = bool(hold)
        self._write(meta, json.dumps(record).encode())

    # -- ObjectStorePort -----------------------------------------------------

    async def put(
        self, ctx: Context, key: str, data: bytes, options: PutOptions | None = None
    ) -> ObjectInfo:
        return await asyncio.to_thread(self._put, ctx, key, data, options)

    async def put_stream(
        self, ctx: Context, key: str, chunks: AsyncIterator[bytes],
        options: PutOptions | None = None,
    ) -> ObjectInfo:
        data = bytearray()
        async for chunk in chunks:
            data += chunk
            if len(data) > self._limit():
                raise self._too_large()
        return await self.put(ctx, key, bytes(data), options)

    async def get(self, ctx: Context, key: str) -> bytes:
        return await asyncio.to_thread(self._get, ctx, key)

    async def get_stream(
        self, ctx: Context, key: str, *, byte_range: tuple[int, int] | None = None
    ) -> AsyncIterator[bytes]:
        data = await self.get(ctx, key)
        if byte_range is not None:
            first, last = byte_range  # both ends included, as HTTP counts
            data = data[first:last + 1]

        async def chunks() -> AsyncIterator[bytes]:
            for at in range(0, len(data), _CHUNK):
                yield data[at:at + _CHUNK]

        return chunks()

    async def head(self, ctx: Context, key: str) -> ObjectInfo | None:
        return await asyncio.to_thread(self._head, ctx, key)

    async def list_objects(
        self, ctx: Context, prefix: str = "", *, limit: int = 1000, after: str | None = None
    ) -> list[ObjectInfo]:
        records = await asyncio.to_thread(self._list, ctx, prefix)
        return [self._info(r) for r in records if after is None or r["key"] > after][:limit]

    async def copy(self, ctx: Context, source: str, target: str) -> ObjectInfo:
        info = await self.head(ctx, source)
        data = await self.get(ctx, source)
        options = PutOptions(
            content_type=info.content_type if info else "application/octet-stream",
            metadata=info.metadata if info else {},
        )
        return await self.put(ctx, target, data, options)

    async def delete(self, ctx: Context, key: str) -> bool:
        return await asyncio.to_thread(self._delete, ctx, key)

    async def delete_prefix(self, ctx: Context, prefix: str) -> int:
        return await asyncio.to_thread(self._delete_prefix, ctx, prefix)

    async def presign_get(self, ctx: Context, key: str, *, expires_in_s: int = 300) -> str:
        raise _refused("A local folder has no download addresses.",
                       "المجلد المحلي لا يقدم عناوين تنزيل.", "no_addresses")

    async def presign_put(
        self, ctx: Context, key: str, *, content_type: str, expires_in_s: int = 300
    ) -> str:
        raise _refused("A local folder has no upload addresses.",
                       "المجلد المحلي لا يقدم عناوين رفع.", "no_addresses")

    async def set_retention(
        self, ctx: Context, key: str, *, retain_until: datetime | None, legal_hold: bool
    ) -> None:
        await asyncio.to_thread(self._retain, ctx, key, retain_until, legal_hold)

    async def health(self) -> bool:
        root = self.config.get("folder")
        return bool(root) and await asyncio.to_thread(
            lambda: Path(str(root)).is_dir() and os.access(str(root), os.W_OK))
