"""The built-in vault: a secret is sealed in Postgres and read back only by reference."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from test_start import ready, run  # noqa: F401 - ready is the fixture

_TENANT = "00000000-0000-7000-8000-00000000e101"


def _ctx():
    from kazmax.kernel.context import Actor, ActorKind, Context
    from kazmax.kernel.ids import TenantId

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
    from kazmax.modules.security.adapters.vault import BuiltinVault
    from kazmax.modules.security.ports import SecretValue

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

    from kazmax.kernel.errors import ConfigError
    from kazmax.modules.security.adapters.vault import BuiltinVault
    from kazmax.modules.security.ports import SecretRef, SecretValue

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


def test_a_master_key_file_is_read_as_exactly_its_bytes(tmp_path) -> None:
    """A key that begins or ends with whitespace is kept; only one trailing newline is dropped."""
    from pathlib import Path

    import pytest

    from kazmax.kernel.errors import ConfigError
    from kazmax.modules.security.adapters.kms_local import LocalMasterKey

    key = b"\n" + bytes(range(31))
    plain = Path(tmp_path) / "master.key"
    plain.write_bytes(key)
    assert LocalMasterKey({"master_key_path": str(plain)})._master() == key
    ending = bytes(range(31)) + b" "
    spaced = Path(tmp_path) / "spaced.key"
    spaced.write_bytes(ending)
    assert LocalMasterKey({"master_key_path": str(spaced)})._master() == ending
    newline = Path(tmp_path) / "newline.key"
    newline.write_bytes(key + b"\n")
    assert LocalMasterKey({"master_key_path": str(newline)})._master() == key
    short = Path(tmp_path) / "short.key"
    short.write_bytes(key[:-1])
    with pytest.raises(ConfigError):
        LocalMasterKey({"master_key_path": str(short)})._master()
    extra = Path(tmp_path) / "extra.key"
    extra.write_bytes(key + b"x")
    with pytest.raises(ConfigError):
        LocalMasterKey({"master_key_path": str(extra)})._master()


async def _sealed(ready: SimpleNamespace) -> None:
    from kazmax.kernel.errors import ConfigError
    from kazmax.modules.security.adapters.vault import BuiltinVault
    from kazmax.modules.security.ports import SecretValue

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
