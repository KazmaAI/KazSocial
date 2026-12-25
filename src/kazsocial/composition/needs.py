"""What ``build_runtime`` is given."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from kazsocial.modules.channels.ports import ChannelConnection


@dataclass(frozen=True, slots=True)
class RuntimeNeeds:
    """The documented dependencies of :func:`build_runtime`."""

    database: object
    registries: object
    modules: Sequence[object]
    #: The models. None: the gateway over the organisation's own provider rows.
    models: object | None = None
    #: ``(host, port)`` of clamd. Without it no file is uploaded.
    scanner: tuple[str, int] | None = None
    #: The master key's file. Without it nobody can be identified, so no consent
    #: is asked and no request is recorded.
    master_key_file: str | None = None
    #: ``(ctx) -> ModelPolicy``: where an organisation lets its text go. Without
    #: one the built gateway asks local models only.
    model_policy: Callable | None = None
    #: X's client factory (docs/progress-x-signin.md). Without one X sign-in,
    #: app access and token refresh are off.
    xdk_client: Callable | None = None
    #: The secret store. The built-in vault over ``database`` and
    #: ``master_key_path`` is built when it is omitted.
    secrets: object | None = None
    #: The declared local master key file (``settings.secrets.master_key_path``):
    #: only the built vault is given it.
    master_key_path: str | None = None
    policies: object | None = None
    moderation: object | None = None
    http: object | None = None
    registry: object | None = None
    connections: tuple[ChannelConnection, ...] = ()
    clock: Callable[[], datetime] | None = None
    #: The object store a channel sends files from. Without one it refuses files.
    objects: object | None = None
    allow_private: bool = False
    lease_s: float = 60.0
    #: The worker's bounded idle check (``runtime.worker.idle_s``).
    idle_s: float | None = None
    #: How often each organisation's housekeeping runs
    #: (``runtime.worker.maintenance_s``).
    maintenance_s: float | None = None
    #: Seconds between polls of one account (``runtime.poll.interval_s``).
    poll_s: float | None = None
    #: The longest one poll may take.
    poll_deadline_s: float | None = None
    #: How many organisations' units run together (``runtime.worker.units``),
    #: lowered to the database pool's limit.
    max_units: int | None = None
    #: Each module's or adapter's own configuration, by module id or by
    #: network or channel id (``base_url``, ``endpoint``, ``secret``, ``now``,
    #: ``http``). The adapter id wins. No adapter sees another's entry.
    module_config: Mapping[str, Mapping[str, object]] | None = None
    #: The public https addresses of the two webhook routes, each with ``{key}``
    #: once in its path, as registered with the platform. Needed only by a
    #: platform whose signature covers the address.
    network_webhook_url: str | None = None
    channel_webhook_url: str | None = None
