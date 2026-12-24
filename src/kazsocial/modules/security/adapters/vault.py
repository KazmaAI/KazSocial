"""The built-in vault: secrets sealed in Postgres with envelope encryption."""

from __future__ import annotations

import base64
import json
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.ids import new_id
from kazsocial.modules.security.ports import (
    KeyId, KeyPurpose, Sealed, SecretMeta, SecretRef, SecretRefId,
    SecretStorePort, SecretValue, WrappedKey,
)


class BuiltinVault(Adapter, SecretStorePort):
    """Built-in encrypted vault.

    ``secret_refs`` holds a reference and its details. ``vault_secrets`` holds
    each version's value sealed with AES-256-GCM under a data key, and that
    data key wrapped by the key-management adapter (envelope encryption). The
    value never leaves this class unsealed, and a reference is all a row or a
    setting ever holds. The associated data binds the organisation, the
    reference and the version, so a sealed value cannot be moved to another.

    It needs the database that keeps the rows; the cipher and the KMS come
    from the configuration, or are the built-in ones over the same database
    and master key.
    """

    option_id = "secrets.vault.builtin"

    def _database(self):
        database = self.config.get("database")
        if database is None:
            raise ConfigError(
                "The built-in vault needs a database. الخزنة المدمجة تحتاج قاعدة بيانات.",
            )
        return database

    def _cipher(self):
        from kazsocial.modules.security.adapters.cipher import AesGcmEnvelopeCipher

        given = self.config.get("cipher")
        if given is not None:
            return given
        return AesGcmEnvelopeCipher(self.config)

    @staticmethod
    def _aad(tenant_id: object, ref_id: object, version: int) -> bytes:
        return f"kazsocial-vault:{tenant_id}:{ref_id}:{version}".encode()

    async def put(self, ctx: Context, name: str, value: SecretValue, *, purpose: str) -> SecretRef:
        ref_id, version = new_id(), 1

        async def work(session):
            # Sealed in the writing transaction: the key's lock is held until the
            # row is stored, so the key cannot be retired in between.
            sealed = await self._cipher().seal(
                ctx, value.reveal().encode(), purpose=KeyPurpose.VAULT,
                aad=self._aad(ctx.tenant_id, ref_id, version),
            )
            await session.execute(
                "insert into secret_refs (id, tenant_id, name, purpose, provider, current_version) "
                "values (%s, %s, %s, %s, 'builtin', %s)",
                (ref_id, ctx.tenant_id, name, purpose, version),
            )
            await session.execute(
                "insert into vault_secrets (id, tenant_id, secret_ref_id, version, algorithm, "
                "nonce, ciphertext, wrapped_data_key, encryption_key_id) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    new_id(), ctx.tenant_id, ref_id, version, sealed.algorithm,
                    sealed.nonce, sealed.ciphertext, sealed.wrapped_key.ciphertext,
                    sealed.wrapped_key.key_id,
                ),
            )
            return SecretRef(SecretRefId(ref_id))

        return await self._database().transaction(ctx, work)

    async def resolve(self, ctx: Context, ref: SecretRef) -> SecretValue:
        columns = (
            "select v.version, v.algorithm, v.nonce, v.ciphertext, v.wrapped_data_key, "
            "v.encryption_key_id, k.version as key_version "
            "from secret_refs r "
            "join vault_secrets v on v.tenant_id = r.tenant_id and v.secret_ref_id = r.id "
            "join encryption_keys k on k.tenant_id = v.tenant_id "
            "and k.id = v.encryption_key_id "
            "where r.tenant_id = %s and r.id = %s and r.deleted_at is null "
            "and v.destroyed_at is null "
        )

        async def work(session):
            if ref.version is None:
                # The current version only: a destroyed one never falls back to an older one.
                return await session.fetch_one(
                    columns + "and v.version = r.current_version",
                    (ctx.tenant_id, ref.id),
                )
            return await session.fetch_one(
                columns + "and v.version = %s",
                (ctx.tenant_id, ref.id, ref.version),
            )

        row = await self._database().transaction(ctx, work)
        if row is None:
            raise ConfigError(
                "The vault has no such secret. الخزنة لا تحوي هذا السر.",
            )
        sealed = Sealed(
            algorithm=str(row["algorithm"]), nonce=row["nonce"], ciphertext=row["ciphertext"],
            wrapped_key=WrappedKey(
                KeyId(row["encryption_key_id"]), int(row["key_version"]),
                row["wrapped_data_key"],
            ),
        )
        raw = await self._cipher().open(
            ctx, sealed, aad=self._aad(ctx.tenant_id, ref.id, int(row["version"])),
        )
        return SecretValue(raw.decode())

    async def resolve_accepted(self, ctx: Context, ref: SecretRef) -> tuple[SecretValue, ...]:
        """The current version, and the one before it until that one is destroyed.

        A previous version that cannot be read now, and is not destroyed, raises.
        """
        current = await self.resolve(ctx, SecretRef(ref.id))

        async def work(session):
            return await session.fetch_value(
                "select v.version from secret_refs r join vault_secrets v "
                "on v.tenant_id = r.tenant_id and v.secret_ref_id = r.id "
                "and v.version = r.current_version - 1 "
                "where r.tenant_id = %s and r.id = %s and r.deleted_at is null "
                "and v.destroyed_at is null",
                (ctx.tenant_id, ref.id),
            )

        previous = await self._database().transaction(ctx, work)
        if previous is None:
            return (current,)
        try:
            older = await self.resolve(ctx, SecretRef(ref.id, version=int(previous)))
        except ConfigError:
            # Left out only when it is gone for good. Any other failure is not
            # an answer: a delivery signed with it must not be called forged.
            if await self._destroyed(ctx, ref, int(previous)):
                return (current,)
            raise
        return (current, older)

    async def _destroyed(self, ctx: Context, ref: SecretRef, version: int) -> bool:
        """True when the store says this version can no longer be opened by anyone."""

        async def work(session):
            return await session.fetch_value(
                "select 1 from secret_refs r join vault_secrets v "
                "on v.tenant_id = r.tenant_id and v.secret_ref_id = r.id "
                "join encryption_keys k on k.tenant_id = v.tenant_id "
                "and k.id = v.encryption_key_id "
                "where r.tenant_id = %s and r.id = %s and r.deleted_at is null "
                "and v.version = %s and v.destroyed_at is null and k.status <> 'destroyed'",
                (ctx.tenant_id, ref.id, version),
            )

        return await self._database().transaction(ctx, work) is None

    async def seal_value(self, ctx: Context, value: SecretValue, *, aad: bytes) -> bytes:
        async def work(session):
            del session  # held for the key's lock, as in ``put``
            sealed = await self._cipher().seal(
                ctx, value.reveal().encode(), purpose=KeyPurpose.VAULT,
                aad=b"kazsocial-value:" + aad,
            )
            parts = [
                sealed.algorithm, sealed.nonce, sealed.ciphertext, sealed.wrapped_key.ciphertext,
            ]
            return json.dumps([
                parts[0], *(base64.b64encode(part).decode() for part in parts[1:]),
                str(sealed.wrapped_key.key_id), sealed.wrapped_key.version,
            ]).encode()

        return await self._database().transaction(ctx, work)

    async def open_value(self, ctx: Context, sealed: bytes, *, aad: bytes) -> SecretValue:
        algorithm, nonce, ciphertext, wrapped, key_id, version = json.loads(sealed)
        envelope = Sealed(
            algorithm=algorithm, nonce=base64.b64decode(nonce),
            ciphertext=base64.b64decode(ciphertext),
            wrapped_key=WrappedKey(
                KeyId(UUID(key_id)), int(version), base64.b64decode(wrapped),
            ),
        )
        raw = await self._cipher().open(ctx, envelope, aad=b"kazsocial-value:" + aad)
        return SecretValue(raw.decode())

    async def rotate(self, ctx: Context, ref: SecretRef, value: SecretValue) -> SecretRef:
        async def work(session):
            # The lock and the write are one transaction: a second rotation waits
            # here and reads the version the first one committed.
            current = await session.fetch_one(
                "select current_version from secret_refs where tenant_id = %s and id = %s "
                "and deleted_at is null for update",
                (ctx.tenant_id, ref.id),
            )
            if current is None:
                raise ConfigError("The vault has no such secret. الخزنة لا تحوي هذا السر.")
            version = int(current["current_version"]) + 1
            sealed = await self._cipher().seal(
                ctx, value.reveal().encode(), purpose=KeyPurpose.VAULT,
                aad=self._aad(ctx.tenant_id, ref.id, version),
            )
            await session.execute(
                "insert into vault_secrets (id, tenant_id, secret_ref_id, version, algorithm, "
                "nonce, ciphertext, wrapped_data_key, encryption_key_id) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    new_id(), ctx.tenant_id, ref.id, version, sealed.algorithm,
                    sealed.nonce, sealed.ciphertext, sealed.wrapped_key.ciphertext,
                    sealed.wrapped_key.key_id,
                ),
            )
            await session.execute(
                "update secret_refs set current_version = %s, rotated_at = now() "
                "where tenant_id = %s and id = %s",
                (version, ctx.tenant_id, ref.id),
            )
            return SecretRef(SecretRefId(ref.id), version=version)

        return await self._database().transaction(ctx, work)

    async def describe(self, ctx: Context, ref: SecretRef) -> SecretMeta:
        async def work(session):
            return await session.fetch_one(
                "select r.id, r.name, r.purpose, r.created_at, r.rotated_at, r.rotation_days, "
                "(select count(*) from vault_secrets v where v.tenant_id = r.tenant_id "
                "and v.secret_ref_id = r.id and v.destroyed_at is null) as versions "
                "from secret_refs r where r.tenant_id = %s and r.id = %s and r.deleted_at is null",
                (ctx.tenant_id, ref.id),
            )

        row = await self._database().transaction(ctx, work)
        if row is None:
            raise ConfigError("The vault has no such secret. الخزنة لا تحوي هذا السر.")
        return SecretMeta(
            ref=SecretRef(SecretRefId(row["id"])), name=str(row["name"]),
            purpose=str(row["purpose"]), created_at=row["created_at"],
            rotated_at=row["rotated_at"],
            rotation_days=None if row["rotation_days"] is None else int(row["rotation_days"]),
            versions=int(row["versions"] or 0),
        )

    async def list_secrets(self, ctx: Context, *, prefix: str = "") -> list[SecretMeta]:
        # The prefix is text the caller wrote, not a LIKE pattern: % and _ are literal.
        pattern = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"

        async def work(session):
            return await session.fetch_all(
                "select r.id, r.name, r.purpose, r.created_at, r.rotated_at, r.rotation_days, "
                "(select count(*) from vault_secrets v where v.tenant_id = r.tenant_id "
                "and v.secret_ref_id = r.id and v.destroyed_at is null) as versions "
                "from secret_refs r where r.tenant_id = %s and r.deleted_at is null "
                "and r.name like %s escape '\\' order by r.name",
                (ctx.tenant_id, pattern),
            )

        rows = await self._database().transaction(ctx, work)
        return [
            SecretMeta(
                ref=SecretRef(SecretRefId(row["id"])), name=str(row["name"]),
                purpose=str(row["purpose"]), created_at=row["created_at"],
                rotated_at=row["rotated_at"],
                rotation_days=None if row["rotation_days"] is None else int(row["rotation_days"]),
                versions=int(row["versions"] or 0),
            )
            for row in rows
        ]

    async def destroy_version(self, ctx: Context, ref: SecretRef, version: int) -> None:
        async def work(session):
            await session.execute(
                "update vault_secrets set destroyed_at = now(), ciphertext = ''::bytea, "
                "nonce = ''::bytea, wrapped_data_key = ''::bytea "
                "where tenant_id = %s and secret_ref_id = %s and version = %s "
                "and destroyed_at is null",
                (ctx.tenant_id, ref.id, version),
            )

        await self._database().transaction(ctx, work)

    async def delete(self, ctx: Context, ref: SecretRef) -> None:
        async def work(session):
            await session.execute(
                "update secret_refs set deleted_at = now() where tenant_id = %s and id = %s "
                "and deleted_at is null",
                (ctx.tenant_id, ref.id),
            )
            await session.execute(
                "update vault_secrets set destroyed_at = now(), ciphertext = ''::bytea, "
                "nonce = ''::bytea, wrapped_data_key = ''::bytea "
                "where tenant_id = %s and secret_ref_id = %s and destroyed_at is null",
                (ctx.tenant_id, ref.id),
            )

        await self._database().transaction(ctx, work)

    async def health(self) -> bool:
        ping = getattr(self._database(), "ping", None)
        if ping is None:
            return False
        try:
            await ping()
        except Exception:
            return False
        return True
