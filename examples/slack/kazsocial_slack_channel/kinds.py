"""A staff channel registers no network, no interaction kind and no floor.

Section 5 of the developer guide says a staff channel has no floors of its
own. Slack's rules are recorded in ``examples/slack/TERMS.md``, with the
page and the date. They are not declared here. ``floors`` and ``check``
belong to ``NetworkPort``, and this module does not implement that port.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.channels.ports import Capability, ChannelCapability

#: What this adapter does with Slack. The desk replaces a card whose words are
#: gone only when the app declares that it edits messages.
CHANNEL_CAPABILITIES = (
    ChannelCapability("slack.capability.buttons", Bilingual("Buttons", "أزرار"), Capability.BUTTONS),
    ChannelCapability("slack.capability.edits", Bilingual("Message edits", "تعديل الرسائل"), Capability.EDITS),
)
