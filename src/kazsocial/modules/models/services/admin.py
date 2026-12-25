"""Model providers, their keys, the routes and the budgets: the command line's and the web's one way.

A key is put in the vault once and never read back. Every change names the version it
changes; the store writes the audit line in the same transaction.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import replace
from datetime import datetime
from uuid import UUID

from kazsocial.kernel.context import ActorKind, Context
from kazsocial.kernel.errors import RefusedBeforeEffect
from kazsocial.kernel.ids import WorkspaceId, new_id
from kazsocial.modules.models.ports import (
    ChatMessage,
    ChatRequest,
    ContentPart,
    MessageRole,
    ModelBudget,
    ModelBudgetId,
    ModelProviderConfig,
    ModelProviderId,
    ModelRole,
    ModelRoute,
    ModelRouteId,
    ModelStorePort,
    ModelTarget,
    PartKind,
    ProviderKind,
)
from kazsocial.modules.security.ports import SecretValue

_LOG = logging.getLogger("kazsocial.models")


def _may(ctx: Context, permission: str) -> None:
    if ctx.actor.kind is not ActorKind.SYSTEM:  # the command line acts as the system
        ctx.require(permission)


def _named(version: datetime | None) -> datetime:
    if version is None:
        raise RefusedBeforeEffect(
            "Name the version you are changing. حدّد الإصدار الذي تغيّره.", reason="version")
    return version


class ModelAdminService:
    """``vault`` keeps keys; ``gateway(ctx)`` gives the gateway a test call goes through."""

    def __init__(
        self, store: ModelStorePort, vault, gateway: Callable[[Context], Awaitable] | None = None,
    ) -> None:
        self._store = store
        self._vault = vault
        self._gateway = gateway

    async def versions(self, ctx: Context) -> Mapping[UUID, datetime]:
        """``id -> updated_at`` of every provider, route and budget."""
        _may(ctx, "model.view")
        return await self._store.versions(ctx)

    async def add_provider(
        self, ctx: Context, option_id: str, name: str, *, kind: ProviderKind,
        base_url: str | None = None, region: str | None = None, key: str | None = None,
        extra: Mapping[str, str] | None = None,
    ) -> ModelProviderId:
        """A new connection. The key, when there is one, goes to the vault."""
        _may(ctx, "model.manage")
        provider = ModelProviderId(new_id())
        config = ModelProviderConfig(
            id=provider, option_id=option_id, name=name, kind=kind, base_url=base_url or None,
            region=region or None, extra=dict(extra or {}))
        await self._keyed(ctx, config, key, None)
        return provider

    async def change_provider(
        self, ctx: Context, provider_id: ModelProviderId, version: datetime, *,
        name: str | None = None, base_url: str | None = None, region: str | None = None,
        enabled: bool | None = None, key: str | None = None,
        extra: Mapping[str, str] | None = None,
    ) -> None:
        """Change what is given. A new key replaces the old one, which is then destroyed."""
        _may(ctx, "model.manage")
        _named(version)
        held = await self._provider(ctx, provider_id)
        changes = {k: v for k, v in (("name", name), ("base_url", base_url), ("region", region),
                                     ("enabled", enabled), ("extra", extra)) if v is not None}
        if base_url is not None and base_url != held.base_url and held.secret_ref and not key:
            raise RefusedBeforeEffect(
                "Give the key again for a new address. أعد إدخال المفتاح للعنوان الجديد.",
                reason="key_for_address")
        await self._keyed(ctx, replace(held, **changes), key, version)

    async def remove_provider(
        self, ctx: Context, provider_id: ModelProviderId, version: datetime, *, confirm: bool = False,
    ) -> tuple[str, ...]:
        """Remove it and its key. A job only it answers is named, and goes only with *confirm*."""
        _may(ctx, "model.manage")
        _named(version)
        held = next((p for p in await self._store.providers(ctx) if p.id == provider_id), None)
        stopped = await self._store.remove_provider(ctx, provider_id, version, confirm=confirm)
        if held is not None and held.secret_ref is not None:
            await self._destroy(ctx, held.secret_ref)
        return stopped

    async def test_provider(self, ctx: Context, provider_id: ModelProviderId, model: str) -> str:
        """One tiny call, counted against the budget like any other; the model that answered."""
        _may(ctx, "model.manage")
        await self._provider(ctx, provider_id)
        gateway = await self._gateway(ctx)
        answer = await gateway.call_with_fallbacks(
            ctx, ModelRoute(new_id(), ModelRole.DRAFTING, ModelTarget(provider_id, model),
                            notify_on_fallback=False),
            ChatRequest(
                (ChatMessage(MessageRole.USER, (ContentPart(PartKind.TEXT, "Answer with OK."),)),),
                role=ModelRole.DRAFTING, max_output_tokens=16))
        return answer.model

    async def set_route(
        self, ctx: Context, role: ModelRole, primary: ModelTarget,
        fallbacks: tuple[ModelTarget, ...] = (), *, route_id: ModelRouteId | None = None,
        version: datetime | None = None, workspace_id: WorkspaceId | None = None,
        max_output_tokens: int = 1024,
    ) -> ModelRouteId:
        """Which model does a job, and the ones after it when it fails. A change names a version."""
        _may(ctx, "model.manage")
        if route_id is not None:
            _named(version)
        known = {p.id for p in await self._store.providers(ctx)}
        if any(target.provider_id not in known for target in (primary, *fallbacks)):
            raise RefusedBeforeEffect("There is no such model provider. لا يوجد هذا المزوّد.",
                                      reason="no_provider")
        return await self._store.save_route(ctx, ModelRoute(
            id=route_id or ModelRouteId(new_id()), role=role, primary=primary, fallbacks=fallbacks,
            workspace_id=workspace_id, max_output_tokens=max_output_tokens), version)

    async def remove_route(self, ctx: Context, route_id: ModelRouteId, version: datetime) -> None:
        """The job has no model of its own after this."""
        _may(ctx, "model.manage")
        await self._store.remove_route(ctx, route_id, _named(version))

    async def save_budget(
        self, ctx: Context, budget: ModelBudget, version: datetime | None = None,
    ) -> ModelBudgetId:
        """Add a limit, or change one by naming its version."""
        _may(ctx, "budget.manage")
        if any(b.id == budget.id for b in await self._store.budgets(ctx)):
            _named(version)
        return await self._store.save_budget(ctx, budget, version)

    async def remove_budget(self, ctx: Context, budget_id: ModelBudgetId, version: datetime) -> None:
        """Take a limit away."""
        _may(ctx, "budget.manage")
        await self._store.remove_budget(ctx, budget_id, _named(version))

    async def _provider(self, ctx: Context, provider_id: ModelProviderId) -> ModelProviderConfig:
        for found in await self._store.providers(ctx):
            if found.id == provider_id:
                return found
        raise RefusedBeforeEffect("There is no such model provider. لا يوجد هذا المزوّد.",
                                  reason="no_provider")

    async def _keyed(
        self, ctx: Context, config: ModelProviderConfig, key: str | None, version: datetime | None,
    ) -> None:
        """Save *config*, with a new key in the vault when one is given."""
        old = config.secret_ref
        if not key:
            await self._store.save_provider(ctx, config, version)
            return
        ref = await self._vault.put(
            ctx, f"model/{config.id}/{new_id()}", SecretValue(key), purpose="model.api_key")
        try:
            await self._store.save_provider(ctx, replace(config, secret_ref=ref), version)
        except RefusedBeforeEffect:
            await self._destroy(ctx, ref)
            raise
        if old is not None:
            await self._destroy(ctx, old)

    async def _destroy(self, ctx: Context, ref) -> None:
        try:
            await self._vault.delete(ctx, ref)
        except Exception as exc:  # noqa: BLE001 - the change itself is made
            _LOG.warning("An old model key was not destroyed: %s", type(exc).__name__)
