"""One supported composition: the whole runtime from installed modules and needs.

``build_runtime`` builds the stores, the governor, the effect service, the
drafting service, the flow loop, the Host and the worker. ``start`` runs it and
``stop`` leaves nothing open. The staff approval path through it is proved in
``test_step11_proof.py`` on Postgres.
"""

from __future__ import annotations

import pytest

from kazsocial.composition import Runtime, RuntimeNeeds, build_runtime
from test_start import run


class _Registries:
    """No registry entries: no adapter is installed in this unit test."""

    entries: tuple = ()


class _EmptyDatabase:
    """No organisation yet: the worker's discovery finds none and asks nothing."""

    async def tenant_ids(self):
        return ()


def _needs() -> RuntimeNeeds:
    return RuntimeNeeds(
        database=_EmptyDatabase(), registries=_Registries(), modules=(),
        secrets=object(), models=object(), policies=object(), moderation=object(),
    )


def test_one_function_builds_the_runtime_and_stop_leaves_nothing_open() -> None:
    async def scenario() -> None:
        runtime = build_runtime(_needs())
        assert isinstance(runtime, Runtime)
        for part in (
            runtime.store, runtime.journal, runtime.flows, runtime.governor,
            runtime.effects, runtime.drafting, runtime.flow, runtime.host, runtime.worker,
        ):
            assert part is not None
        assert runtime.desks == {} and runtime.desk is None
        await runtime.start()
        assert runtime.worker._task is not None
        await runtime.stop()
        assert runtime.worker._task is None, "stop left the worker open"
        await runtime.start()
        await runtime.stop()

    run(scenario())


def test_a_start_that_fails_leaves_nothing_running() -> None:
    """K4: a failure half way through start() leaves nothing running."""

    async def scenario() -> None:
        runtime = build_runtime(_needs())
        original = runtime.worker

        class _Broken:
            def start(self) -> None:
                raise RuntimeError("the loop is gone")

            async def stop(self) -> None:
                raise AssertionError("stop reached a worker that never started")

        runtime.worker = _Broken()
        with pytest.raises(RuntimeError):
            await runtime.start()
        assert runtime.started is False
        await runtime.stop()
        runtime.worker = original
        await runtime.start()
        await runtime.stop()

    run(scenario())


def test_the_runtime_binds_one_desk_per_connection() -> None:
    async def scenario() -> None:
        from uuid import uuid4

        from kazsocial.modules.channels.ports import ChannelConnection

        class _Channel:
            pass

        class _Registry:
            def channel(self, adapter):
                return _Channel()

            def streaming_channels(self):
                return ()

        connection = ChannelConnection(
            id=uuid4(), kind="channel.telegram", name="desk", adapter="channel.telegram",
        )
        needs = _needs()
        runtime = build_runtime(RuntimeNeeds(
            database=needs.database, registries=needs.registries, modules=(),
            secrets=needs.secrets, models=needs.models, policies=needs.policies,
            moderation=needs.moderation, registry=_Registry(), connections=(connection,),
        ))
        assert list(runtime.desks) == [str(connection.id)]
        assert runtime.desk is runtime.desks[str(connection.id)]
        assert runtime.desk.connection == connection
        # K1: the flow loop gets the directory, not one desk, and every desk
        # reports a reviewer change back to it.
        assert runtime.flow._approvals is runtime.directory
        assert runtime.desk._cards_changed == runtime.flow._cards_changed

    run(scenario())


def test_the_declared_master_key_path_builds_the_vault(tmp_path, monkeypatch) -> None:
    """The install's master key file reaches the vault, and no adapter is told where it is."""
    from kazsocial.modules.runtime.services.registry import build_registry
    from kazsocial.modules.security.adapters.vault import BuiltinVault

    seen: dict = {}
    real = build_registry

    def capture(modules, registries, config):
        seen.update(config)
        return real(modules, registries, config)

    monkeypatch.setattr("kazsocial.composition.build_registry", capture)
    path = tmp_path / "master.key"
    path.write_bytes(bytes(range(32)))
    build_runtime(RuntimeNeeds(
        database=_EmptyDatabase(), registries=_Registries(), modules=(),
        models=object(), policies=object(), moderation=object(),
        master_key_path=str(path),
    ))
    vault = seen["secrets"]
    assert isinstance(vault, BuiltinVault)
    assert vault.config["master_key_path"] == str(path)
    assert "master_key_path" not in seen


def test_the_runtime_reads_a_stored_connection_through_the_store_reader() -> None:
    """The desk sees the adapter, settings and locale stored in the row, as the store reads it."""
    from uuid import UUID, uuid4

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.i18n import Locale
    from kazsocial.kernel.ids import TenantId

    row = {
        "id": uuid4(), "kind": "channel.telegram", "adapter": "channel.telegram.alt",
        "name": "stored", "workspace_id": None, "status": "active",
        "bot_token_ref_id": None, "signing_secret_ref_id": None, "app_id": "bot-9",
        "settings": {"team": "desk"}, "mention_gated": False, "groups_allowed": True,
        "linked_only": True, "default_locale": "ar", "extra_secret_refs": {},
    }

    class _Session:
        async def fetch_all(self, sql, params=()):
            return [row]

    class _Database:
        async def transaction(self, ctx, work):
            return await work(_Session())

    class _Registry:
        def channel(self, adapter):
            return object()

        def streaming_channels(self):
            return ()

    needs = _needs()
    runtime = build_runtime(RuntimeNeeds(
        database=_Database(), registries=_Registries(), modules=(), secrets=needs.secrets,
        models=object(), policies=object(), moderation=object(), registry=_Registry(),
    ))
    ctx = Context(
        tenant_id=TenantId(UUID("00000000-0000-7000-8000-0000000000f1")),
        actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="reader",
    )
    desk = run(runtime.directory.desk_for(ctx))
    assert desk.connection.adapter == "channel.telegram.alt"
    assert dict(desk.connection.settings) == {"team": "desk"}
    assert desk.connection.mention_gated is False
    assert desk.connection.default_locale is Locale.AR


def test_the_worker_runs_the_private_text_cleanup() -> None:
    """Second 16: the composition hands the real service to the worker's unit."""
    from kazsocial.modules.conversations.services.private import PrivateTextService

    async def scenario() -> None:
        runtime = build_runtime(_needs())
        assert isinstance(runtime.maintenance, PrivateTextService)
        jobs = runtime.worker._maintenance.jobs
        assert jobs[:3] == (
            runtime.maintenance.clear_expired_private_text,
            runtime.host.apply_content_limits, runtime.host.erase_due,
        )
        assert [job.__name__ for job in jobs[3:]] == ["close_cut_off_runs"]

    run(scenario())
