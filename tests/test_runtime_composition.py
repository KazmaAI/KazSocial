"""One supported composition: the whole runtime from installed modules and needs.

``build_runtime`` builds the stores, the governor, the effect service, the
drafting service, the flow loop, the Host and the worker. ``start`` runs it and
``stop`` leaves nothing open. The staff approval path through it is proved in
``test_step11_proof.py`` on Postgres.
"""

from __future__ import annotations

from kazmax.composition import Runtime, RuntimeNeeds, build_runtime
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


def test_the_runtime_binds_one_desk_per_connection() -> None:
    async def scenario() -> None:
        from uuid import uuid4

        from kazmax.modules.channels.ports import ChannelConnection

        class _Channel:
            pass

        class _Registry:
            def channel(self, adapter):
                return _Channel()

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
        assert runtime.flow._approvals is runtime.desk

    run(scenario())
