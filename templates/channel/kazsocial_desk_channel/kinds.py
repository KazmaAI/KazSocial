"""A staff channel registers no network, no interaction kind and no floor.

A staff channel declares no floors. Rules of the chat app the organisation
already uses are not floors of this module. This file keeps the module shape.

``CHANNEL_CAPABILITIES`` is what this chat app's official API supports. The
channel reads it from here, in its own module, so a new app does not edit a
central mapping. Declare only what the app really has.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.channels.ports import Capability, ChannelCapability

CHANNEL_CAPABILITIES = (
    ChannelCapability("desk.capability.buttons", Bilingual("Buttons", "أزرار"), Capability.BUTTONS),
    ChannelCapability("desk.capability.webhooks", Bilingual("Webhooks", "خطافات الويب"), Capability.WEBHOOKS),
)
