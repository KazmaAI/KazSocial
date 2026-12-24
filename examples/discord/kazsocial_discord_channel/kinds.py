"""A staff channel registers no network, no interaction kind and no floor.

A staff channel declares no floors. Rules of the chat app the organisation
already uses are not floors of this module. This file keeps the module shape.

``CHANNEL_CAPABILITIES`` is what this chat app's official API supports. The
channel reads it from here, in its own module, so a new app does not edit a
central mapping. Declare only what the app really has. The starter names two
capabilities; Discord has buttons and interaction webhooks, and this module
declares only the capabilities the starter's enum names.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.channels.ports import Capability, ChannelCapability

CHANNEL_CAPABILITIES = (
    ChannelCapability("discord.capability.buttons", Bilingual("Buttons", "أزرار"), Capability.BUTTONS),
    ChannelCapability("discord.capability.webhooks", Bilingual("Webhooks", "خطافات الويب"), Capability.WEBHOOKS),
    ChannelCapability("discord.capability.edits", Bilingual("Message edits", "تعديل الرسائل"), Capability.EDITS),
)
