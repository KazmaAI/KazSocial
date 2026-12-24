"""The runtime has no port of its own.

It uses the network port, the channel port and the effect journal. Adapters
are built from the catalogue and injected into the services that already
exist. A lower module cannot import this one.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class NetworkWebhookReply:
    """What the HTTP layer answers a platform, from ``Host.receive_webhook``.

    ``status`` is 200 (taken, or a challenge answered), 401 (refused: an unknown
    key and a bad signature look the same) or 503 (deliver it again).
    ``taken`` counts the items stored or recorded, ``dropped`` the items that
    named an account not connected here or that the core refused.
    """

    status: int = 200
    body: bytes = b""
    headers: Mapping[str, str] = field(default_factory=dict)
    taken: int = 0
    dropped: int = 0
    #: True when this answers a platform's challenge rather than a delivery.
    challenge: bool = False
