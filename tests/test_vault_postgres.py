"""The built-in vault: a secret is sealed in Postgres and read back only by reference."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from test_start import ready, run  # noqa: F401 - ready is the fixture

_TENANT = "00000000-0000-7000-8000-00000000e101"


def _ctx():
    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId

    return Context(
        tenant_id=TenantId(UUID(_TENANT)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="vault",
    )


def test_a_secret_is_sealed_stored_and_resolved(ready: SimpleNamespace) -> None:
    run(_sealed(ready))


def test_a_list_prefix_is_not_a_pattern(ready: SimpleNamespace) -> None:
    """``%`` and ``_`` in a prefix are literal characters, as the caller wrote them."""
    run(_prefix(ready))


async def _prefix(ready: SimpleNamespace) -> None:
    from kazsocial.modules.security.adapters.vault import BuiltinVault
    from kazsocial.modules.security.ports import SecretValue

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'vault', 'Vault', 'خزنة', 'company') on conflict (id) do nothing"
    )
    ctx = _ctx()
    vault = BuiltinVault({"database": ready.app, "master_key": bytes(range(32))})
    for name in ("a%b", "a_b", "axb"):
        await vault.put(ctx, name, SecretValue(name), purpose="channel")
    assert [item.name for item in await vault.list_secrets(ctx, prefix="a%")] == ["a%b"]
    assert [item.name for item in await vault.list_secrets(ctx, prefix="a_")] == ["a_b"]
    assert [item.name for item in await vault.list_secrets(ctx, prefix="a")] == [
        "a%b", "a_b", "axb",
    ]


def test_a_destroyed_current_version_is_not_resolved_from_an_older_one(
    ready: SimpleNamespace,
) -> None:
    """Resolving without a version reads current_version, and a deleted reference refuses."""
    run(_destroyed_current(ready))


async def _destroyed_current(ready: SimpleNamespace) -> None:
    import pytest

    from kazsocial.kernel.errors import ConfigError
    from kazsocial.modules.security.adapters.vault import BuiltinVault
    from kazsocial.modules.security.ports import SecretRef, SecretValue

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'vault', 'Vault', 'خزنة', 'company') on conflict (id) do nothing"
    )
    ctx = _ctx()
    vault = BuiltinVault({"database": ready.app, "master_key": bytes(range(32))})
    ref = await vault.put(ctx, "destroyed-current", SecretValue("first"), purpose="channel")
    await vault.rotate(ctx, ref, SecretValue("second"))
    await vault.destroy_version(ctx, ref, 2)
    with pytest.raises(ConfigError):
        await vault.resolve(ctx, ref)
    assert (await vault.resolve(ctx, SecretRef(ref.id, version=1))).reveal() == "first"
    await vault.delete(ctx, ref)
    with pytest.raises(ConfigError):
        await vault.resolve(ctx, SecretRef(ref.id, version=1))


class _SlowSession:
    """A session that holds every match of one statement until both callers have read."""

    def __init__(self, inner, marker: str) -> None:
        self._inner = inner
        self._marker = marker

    async def fetch_one(self, sql, params=()):
        row = await self._inner.fetch_one(sql, params)
        if self._marker in sql:
            # The other caller reads the same state before either writes.
            await self._inner.fetch_value("select pg_sleep(0.5)")
        return row

    def __getattr__(self, name):
        return getattr(self._inner, name)


class _SlowDatabase:
    """The real database, with one statement slowed after it reads."""

    def __init__(self, inner, marker: str) -> None:
        self._inner = inner
        self._marker = marker

    async def transaction(self, ctx, work, **kwargs):
        return await self._inner.transaction(
            ctx, lambda session: work(_SlowSession(session, self._marker)), **kwargs,
        )

    def __getattr__(self, name):
        return getattr(self._inner, name)


def test_two_rotations_at_once_give_two_versions(ready: SimpleNamespace) -> None:
    """The lock and the write are one transaction: no raw database error, versions in order."""
    run(_rotations(ready))


async def _rotations(ready: SimpleNamespace) -> None:
    import asyncio

    from kazsocial.modules.security.adapters.vault import BuiltinVault
    from kazsocial.modules.security.ports import SecretValue

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'vault', 'Vault', 'خزنة', 'company') on conflict (id) do nothing"
    )
    ctx = _ctx()
    plain = BuiltinVault({"database": ready.app, "master_key": bytes(range(32))})
    ref = await plain.put(ctx, "rotation-race", SecretValue("first"), purpose="channel")
    vault = BuiltinVault({
        "database": _SlowDatabase(ready.app, "current_version from secret_refs"),
        "master_key": bytes(range(32)),
    })
    barrier = asyncio.Barrier(2)

    async def rotate(value: str):
        await barrier.wait()
        return await vault.rotate(ctx, ref, SecretValue(value))

    results = await asyncio.gather(rotate("second"), rotate("third"), return_exceptions=True)
    assert not [item for item in results if isinstance(item, Exception)], results
    assert sorted(item.version for item in results) == [2, 3]
    described = await plain.describe(ctx, ref)
    assert described.versions == 3
    assert (await plain.resolve(ctx, ref)).reveal() in ("second", "third")


def test_two_first_uses_of_the_master_key_make_one_active_key(ready: SimpleNamespace) -> None:
    """Two first uses at once give one active key, not a unique violation."""
    run(_first_uses(ready))


async def _first_uses(ready: SimpleNamespace) -> None:
    import asyncio

    from kazsocial.modules.security.adapters.kms_local import LocalMasterKey
    from kazsocial.modules.security.ports import KeyPurpose

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'vault', 'Vault', 'خزنة', 'company') on conflict (id) do nothing"
    )
    await ready.migrator.execute(
        f"delete from vault_secrets where tenant_id = '{_TENANT}'; "
        f"delete from encryption_keys where tenant_id = '{_TENANT}'"
    )
    ctx = _ctx()
    kms = LocalMasterKey({
        "database": _SlowDatabase(ready.app, "and status = 'active'"),
        "master_key": bytes(range(32)),
    })
    barrier = asyncio.Barrier(2)

    async def first_use():
        await barrier.wait()
        return await kms.wrap(ctx, KeyPurpose.VAULT, bytes(range(32)))

    results = await asyncio.gather(first_use(), first_use(), return_exceptions=True)
    assert not [item for item in results if isinstance(item, Exception)], results
    assert results[0].key_id == results[1].key_id
    active = await ready.app.transaction(ctx, lambda session: session.fetch_value(
        "select count(*) from encryption_keys where status = 'active'",
    ))
    assert int(active) == 1


def test_a_key_live_secrets_need_is_not_retired(ready: SimpleNamespace) -> None:
    """A master key version is kept while one undestroyed secret still uses it."""
    run(_retire(ready))


async def _retire(ready: SimpleNamespace) -> None:
    import pytest

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.kernel.ids import TenantId
    from kazsocial.modules.security.adapters.kms_local import LocalMasterKey
    from kazsocial.modules.security.adapters.vault import BuiltinVault
    from kazsocial.modules.security.ports import KeyId, KeyPurpose, SecretValue

    tenant = "00000000-0000-7000-8000-00000000e102"
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'vault-retire', 'Vault', 'خزنة', 'company') on conflict (id) do nothing"
    )
    ctx = Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="retire",
    )
    kms = LocalMasterKey({"database": ready.app, "master_key": bytes(range(32))})
    vault = BuiltinVault({"database": ready.app, "master_key": bytes(range(32))})
    ref = await vault.put(ctx, "retire-hold", SecretValue("kept"), purpose="channel")
    row = await ready.app.transaction(ctx, lambda session: session.fetch_one(
        "select v.encryption_key_id, k.version from vault_secrets v "
        "join encryption_keys k on k.tenant_id = v.tenant_id and k.id = v.encryption_key_id "
        "where v.secret_ref_id = %s",
        (ref.id,),
    ))
    key_id, version = KeyId(row["encryption_key_id"]), int(row["version"])
    with pytest.raises(ConfigError, match="مستعمل|used"):
        await kms.retire_version(ctx, key_id, version)
    await vault.destroy_version(ctx, ref, 1)
    await kms.retire_version(ctx, key_id, version)
    status = await ready.app.transaction(ctx, lambda session: session.fetch_value(
        "select status from encryption_keys where id = %s", (key_id,),
    ))
    assert status == "retired"
    assert await kms.list_versions(ctx, KeyPurpose.VAULT)


def test_a_master_key_file_is_read_as_exactly_its_bytes(tmp_path) -> None:
    """A key that begins or ends with whitespace is kept; only one trailing newline is dropped."""
    from pathlib import Path

    import pytest

    from kazsocial.kernel.errors import ConfigError
    from kazsocial.modules.security.adapters.kms_local import LocalMasterKey

    key = b"\n" + bytes(range(31))
    plain = Path(tmp_path) / "master.key"
    plain.write_bytes(key)
    assert run(LocalMasterKey({"master_key_path": str(plain)})._master()) == key
    ending = bytes(range(31)) + b" "
    spaced = Path(tmp_path) / "spaced.key"
    spaced.write_bytes(ending)
    assert run(LocalMasterKey({"master_key_path": str(spaced)})._master()) == ending
    newline = Path(tmp_path) / "newline.key"
    newline.write_bytes(key + b"\n")
    assert run(LocalMasterKey({"master_key_path": str(newline)})._master()) == key
    short = Path(tmp_path) / "short.key"
    short.write_bytes(key[:-1])
    with pytest.raises(ConfigError):
        run(LocalMasterKey({"master_key_path": str(short)})._master())
    extra = Path(tmp_path) / "extra.key"
    extra.write_bytes(key + b"x")
    with pytest.raises(ConfigError):
        run(LocalMasterKey({"master_key_path": str(extra)})._master())


async def _sealed(ready: SimpleNamespace) -> None:
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.modules.security.adapters.vault import BuiltinVault
    from kazsocial.modules.security.ports import SecretValue

    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{_TENANT}', 'vault', 'Vault', 'خزنة', 'company') on conflict (id) do nothing"
    )
    ctx = _ctx()
    master = bytes(range(32))
    vault = BuiltinVault({"database": ready.app, "master_key": master})
    ref = await vault.put(ctx, "hook-secret", SecretValue("s3cr3t-hook"), purpose="channel")
    assert ref.uri().startswith("secret://")
    resolved = await vault.resolve(ctx, ref)
    assert resolved.reveal() == "s3cr3t-hook"
    assert "s3cr3t-hook" not in repr(resolved)
    stored = await ready.migrator.fetch_text(
        "select count(*)::text from vault_secrets where secret_ref_id = "
        f"'{ref.id}' and ciphertext <> convert_to('s3cr3t-hook', 'UTF8') "
        "and wrapped_data_key <> ''::bytea"
    )
    assert stored == "1", "the value was stored unsealed"
    other = BuiltinVault({"database": ready.app, "master_key": bytes([9]) * 32})
    with pytest.raises(ConfigError):
        await other.resolve(ctx, ref)
    rotated = await vault.rotate(ctx, ref, SecretValue("s3cr3t-hook-2"))
    assert (await vault.resolve(ctx, ref)).reveal() == "s3cr3t-hook-2"
    assert (await vault.resolve(ctx, rotated)).reveal() == "s3cr3t-hook-2"
    described = await vault.describe(ctx, ref)
    assert described.versions == 2
    assert "s3cr3t-hook" not in repr(described)
    assert [item.name for item in await vault.list_secrets(ctx, prefix="hook")] == [
        "hook-secret",
    ]
    await vault.destroy_version(ctx, ref, 1)
    assert (await vault.resolve(ctx, ref)).reveal() == "s3cr3t-hook-2"
    assert await vault.health() is True
    await vault.delete(ctx, ref)
    with pytest.raises(ConfigError):
        await vault.resolve(ctx, ref)


def test_a_key_is_not_retired_while_a_secret_is_being_saved_with_it(ready: SimpleNamespace) -> None:
    """A retire that runs between the sealing and the insert would lose the secret for good."""
    run(_retire_during_put(ready))


async def _retire_during_put(ready: SimpleNamespace) -> None:
    import asyncio

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.kernel.ids import TenantId
    from kazsocial.modules.security.adapters.cipher import AesGcmEnvelopeCipher
    from kazsocial.modules.security.adapters.kms_local import LocalMasterKey
    from kazsocial.modules.security.adapters.vault import BuiltinVault
    from kazsocial.modules.security.ports import KeyPurpose, SecretValue

    tenant = "00000000-0000-7000-8000-00000000e1d1"
    await ready.migrator.execute(
        "insert into tenants (id, slug, name_en, name_ar, kind) values "
        f"('{tenant}', 'vault-race', 'Vault', 'خزنة', 'company') on conflict (id) do nothing"
    )
    ctx = Context(
        tenant_id=TenantId(UUID(tenant)), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="retire-race",
    )
    config = {"database": ready.app, "master_key": bytes(range(32))}
    kms = LocalMasterKey(config)
    key = await kms.create_key(ctx, KeyPurpose.VAULT)
    sealed, go_on = asyncio.Event(), asyncio.Event()

    class Slow(AesGcmEnvelopeCipher):
        async def seal(self, *args, **kwargs):
            found = await super().seal(*args, **kwargs)
            sealed.set()
            await go_on.wait()
            return found

    vault = BuiltinVault({**config, "cipher": Slow(config)})
    saving = asyncio.create_task(vault.put(ctx, "race", SecretValue("kept"), purpose="channel"))
    await sealed.wait()
    retiring = asyncio.create_task(kms.retire_version(ctx, key.key_id, key.version))
    await asyncio.sleep(0.3)
    go_on.set()
    ref = await saving
    outcome = (await asyncio.gather(retiring, return_exceptions=True))[0]
    assert (await vault.resolve(ctx, ref)).reveal() == "kept"
    assert isinstance(outcome, ConfigError), outcome
