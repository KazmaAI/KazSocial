"""A local master key, for installs with no outside KMS."""

from __future__ import annotations

import asyncio
import os
import threading
from concurrent.futures import Future
from pathlib import Path

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import new_id
from kazsocial.modules.security.ports import (
    KeyId, KeyManagementPort, KeyPurpose, KeyStatus, KeyVersion, WrappedKey,
)
from kazsocial.modules.storage.ports import CouldNotTell

_KEY_BYTES = 32
_NONCE_BYTES = 12

#: One read of each key file at a time: a file system that stalls holds one
#: thread for each file, however many callers wait.
_reads: dict[str, Future] = {}
_reads_lock = threading.Lock()


def _file_bytes(path: str) -> Future:
    """The bytes of *path*, read off the event loop in a thread of its own.

    Not the loop's executor: a read that never returns would hold one of its
    threads, and the shutdown of the loop.
    """
    with _reads_lock:
        found = _reads.get(path)
        if found is not None:
            return found
        found = _reads[path] = Future()

    def read() -> None:
        try:
            raw, failed = Path(path).read_bytes(), None
        except BaseException as exc:
            raw, failed = b"", exc
        with _reads_lock:  # nothing here keeps the key once it is handed over
            del _reads[path]
        if failed is None:
            found.set_result(raw)
        else:
            found.set_exception(failed)

    threading.Thread(target=read, daemon=True, name="kazsocial-master-key").start()
    return found


class LocalMasterKey(Adapter, KeyManagementPort):
    """Local master key: a 256-bit key from a file outside the data directory.

    It wraps data keys with AES-256-GCM, through ``cryptography``, and never
    leaves this adapters package. The wrapped key is ``nonce || ciphertext``,
    bound to the key row it belongs to. ``encryption_keys`` keeps the versions;
    the master key itself is only in the file (or ``master_key`` in a test's
    configuration), never in the database.

    A key that is not configured, or not 32 bytes, is a ``ConfigError``: the
    install refuses rather than wrapping under a guess. A key file that cannot
    be read now, or not in time, is ``CouldNotTell``: the work is kept and
    tried again, and is never answered as a missing secret.
    """

    option_id = "secrets.kms.local"

    #: The longest a caller waits for the key file.
    _READ_DEADLINE_S = 5.0

    async def _master(self) -> bytes:
        given = self.config.get("master_key")
        if isinstance(given, bytes) and len(given) == _KEY_BYTES:
            return given
        named = self.config.get("master_key_path")
        if not named:
            raise ConfigError(
                "The local master key needs a file outside the data directory. "
                "المفتاح الرئيسي المحلي يحتاج ملفا خارج مجلد البيانات.",
            )
        try:
            # Shielded: one caller that stops waiting does not end the read for the others.
            raw = await asyncio.wait_for(
                asyncio.shield(asyncio.wrap_future(_file_bytes(str(named)))),
                self._READ_DEADLINE_S,
            )
        except OSError as exc:  # a timeout is one of these
            raise CouldNotTell("the local master key file") from exc
        # The key is exactly its bytes. Only one trailing line ending of a
        # longer file is dropped; a whitespace byte inside the 32 is part of it.
        key = raw
        if len(raw) > _KEY_BYTES:
            if raw.endswith(b"\r\n"):
                key = raw[:-2]
            elif raw.endswith(b"\n"):
                key = raw[:-1]
        if len(key) != _KEY_BYTES:
            raise ConfigError(
                "The local master key must be 32 bytes. يجب أن يكون المفتاح الرئيسي 32 بايت.",
            )
        return key

    def _database(self):
        database = self.config.get("database")
        if database is None:
            raise ConfigError(
                "The local master key needs the database that keeps its versions. "
                "المفتاح الرئيسي المحلي يحتاج قاعدة البيانات التي تحفظ إصداراته.",
            )
        return database

    @staticmethod
    def _aad(key_id: object) -> bytes:
        return f"kazsocial-kms:{key_id}".encode()

    def _wrap_bytes(self, master: bytes, key_id: object, data_key: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        nonce = os.urandom(_NONCE_BYTES)
        return nonce + AESGCM(master).encrypt(nonce, data_key, self._aad(key_id))

    def _unwrap_bytes(self, master: bytes, key_id: object, blob: bytes) -> bytes:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        if len(blob) <= _NONCE_BYTES:
            raise ConfigError("The wrapped key is not readable. المفتاح الملفوف غير مقروء.")
        try:
            return AESGCM(master).decrypt(
                blob[:_NONCE_BYTES], blob[_NONCE_BYTES:], self._aad(key_id),
            )
        except Exception as exc:
            raise ConfigError(
                "The wrapped key could not be opened. تعذّر فتح المفتاح الملفوف.",
            ) from exc

    @staticmethod
    def _version(row) -> KeyVersion:
        return KeyVersion(
            key_id=KeyId(row["id"]), version=int(row["version"]),
            purpose=KeyPurpose(str(row["purpose"])), status=KeyStatus(str(row["status"])),
            provider=str(row["provider"]), created_at=row["created_at"],
        )

    @staticmethod
    async def _lock(session, ctx, purpose: str) -> None:
        """One change at a time to this organisation's keys of one purpose, until the commit."""
        await session.fetch_value(
            "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"kazsocial-kms:{ctx.tenant_id}:{purpose}",),
        )

    async def _active(self, session, ctx, purpose: KeyPurpose):
        """The active key row for this purpose, made if there is none.

        One transaction at a time per organisation and purpose: two first uses
        at once make one key, and two rotations give two versions in order,
        instead of a unique violation from the database.
        """
        await self._lock(session, ctx, purpose.value)
        row = await session.fetch_one(
            "select id, version, purpose, status, provider, created_at from encryption_keys "
            "where tenant_id = %s and purpose = %s and status = 'active'",
            (ctx.tenant_id, purpose.value),
        )
        if row is not None:
            return row
        latest = await session.fetch_value(
            "select coalesce(max(version), 0) from encryption_keys "
            "where tenant_id = %s and purpose = %s",
            (ctx.tenant_id, purpose.value),
        )
        return await session.fetch_one(
            "insert into encryption_keys "
            "(id, tenant_id, purpose, provider, version, status, activated_at) "
            "values (%s, %s, %s, 'local', %s, 'active', now()) "
            "returning id, version, purpose, status, provider, created_at",
            (new_id(), ctx.tenant_id, purpose.value, int(latest or 0) + 1),
        )

    async def create_key(self, ctx: Context, purpose: KeyPurpose) -> KeyVersion:
        async def work(session):
            return self._version(await self._active(session, ctx, purpose))

        return await self._database().transaction(ctx, work)

    async def derive(self, ctx: Context, label: str) -> bytes:
        """A stable key for *label* in this organisation. It changes with the master key."""
        import hashlib
        import hmac

        named = f"kazsocial/derive/v1|{ctx.tenant_id}|{label}".encode()
        return hmac.new(await self._master(), named, hashlib.sha256).digest()

    async def generate_data_key(self, ctx: Context, purpose: KeyPurpose) -> tuple[bytes, WrappedKey]:
        data_key = os.urandom(_KEY_BYTES)
        master = await self._master()  # before the key's lock is taken

        async def work(session):
            row = await self._active(session, ctx, purpose)
            return WrappedKey(
                KeyId(row["id"]), int(row["version"]),
                self._wrap_bytes(master, row["id"], data_key),
            )

        return data_key, await self._database().transaction(ctx, work)

    async def wrap(self, ctx: Context, purpose: KeyPurpose, plaintext_key: bytes) -> WrappedKey:
        master = await self._master()

        async def work(session):
            row = await self._active(session, ctx, purpose)
            return WrappedKey(
                KeyId(row["id"]), int(row["version"]),
                self._wrap_bytes(master, row["id"], plaintext_key),
            )

        return await self._database().transaction(ctx, work)

    async def unwrap(self, ctx: Context, wrapped: WrappedKey) -> bytes:
        async def work(session):
            row = await session.fetch_one(
                "select id, status from encryption_keys where tenant_id = %s and id = %s",
                (ctx.tenant_id, wrapped.key_id),
            )
            if row is None or str(row["status"]) in ("retired", "destroyed"):
                raise ConfigError(
                    "The data key's version is not usable. إصدار مفتاح البيانات غير صالح.",
                )
            return row

        row = await self._database().transaction(ctx, work)
        return self._unwrap_bytes(await self._master(), row["id"], wrapped.ciphertext)

    async def rewrap(self, ctx: Context, wrapped: WrappedKey) -> WrappedKey:
        data_key = await self.unwrap(ctx, wrapped)
        header = await self._database().transaction(
            ctx, lambda session: session.fetch_one(
                "select purpose from encryption_keys where tenant_id = %s and id = %s",
                (ctx.tenant_id, wrapped.key_id),
            ),
        )
        return await self.wrap(ctx, KeyPurpose(str(header["purpose"])), data_key)

    async def rotate(self, ctx: Context, purpose: KeyPurpose) -> KeyVersion:
        async def work(session):
            await session.execute(
                "update encryption_keys set status = 'retiring', retire_after = now() "
                "where tenant_id = %s and purpose = %s and status = 'active'",
                (ctx.tenant_id, purpose.value),
            )
            return self._version(await self._active(session, ctx, purpose))

        return await self._database().transaction(ctx, work)

    async def list_versions(self, ctx: Context, purpose: KeyPurpose) -> list[KeyVersion]:
        async def work(session):
            rows = await session.fetch_all(
                "select id, version, purpose, status, provider, created_at "
                "from encryption_keys where tenant_id = %s and purpose = %s "
                "order by version",
                (ctx.tenant_id, purpose.value),
            )
            return [self._version(row) for row in rows]

        return await self._database().transaction(ctx, work)

    async def retire_version(self, ctx: Context, key_id: KeyId, version: int) -> None:
        async def work(session):
            purpose = await session.fetch_value(
                "select purpose from encryption_keys where tenant_id = %s and id = %s",
                (ctx.tenant_id, key_id),
            )
            if purpose is not None:
                # A save under way holds this lock until its row is stored.
                await self._lock(session, ctx, str(purpose))
            live = await session.fetch_value(
                "select exists (select 1 from vault_secrets where tenant_id = %s "
                "and encryption_key_id = %s and destroyed_at is null)",
                (ctx.tenant_id, key_id),
            )
            if live is True:
                raise ConfigError(
                    "A live secret still uses this key version. "
                    "الإصدار لا يزال مستعملا بسر حي.",
                )
            await session.execute(
                "update encryption_keys set status = 'retired', retired_at = now() "
                "where tenant_id = %s and id = %s and version = %s "
                "and status in ('retiring', 'active')",
                (ctx.tenant_id, key_id, version),
            )

        await self._database().transaction(ctx, work)

    async def health(self) -> bool:
        try:
            await self._master()
        except (ConfigError, CouldNotTell):
            return False
        return True

