"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_AREA = "slack.channel"
_PKG = "kazsocial_slack_channel"

OPTIONS = (
    Option("slack.channel", _AREA, B("Slack channel", "قناة سلاك"),
           f"py:{_PKG}.adapters.channel:SlackChannel",
           notes="ChannelPort stub. Nothing is sent until a method is wired."),
    Option("slack.table.chats", _AREA, B("Staff chats", "محادثات الموظفين"),
           "table:slack_chats"),
    Option("slack.table.installs", _AREA,
           B("Signing-secret references", "مراجع سر التوقيع"),
           "table:slack_installs",
           notes="The column holds a secret:// reference or is empty. The secret is never stored."),
    Option("slack.card.version", _AREA,
           B("Card bound to the shown version", "بطاقة مربوطة بالإصدار المعروض"),
           f"py:{_PKG}.checks:version_shown",
           notes="An approval matches only the draft version on the card. The governor owns the decision."),
    Option("slack.send_card", _AREA,
           B("Send an approval card", "إرسال بطاقة اعتماد"),
           f"py:{_PKG}.adapters.channel:SlackChannel.send_card",
           status=Status.WIRED,
           notes="Wired. The simulator address is base_url in the adapter configuration."),
)
