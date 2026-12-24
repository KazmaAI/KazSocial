"""Settings this network owns. A profile may set a lower maximum. Not a higher one."""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual

#: Documented default. docs.joinmastodon.org/api/rate-limits/ read 18 December 2026.
RATE_MAX = 300
RATE_WINDOW_S = 300


@dataclass(frozen=True, slots=True)
class Setting:
    """A setting id, its title, and the floor on its value."""

    id: str
    title: Bilingual
    notes: str = ""
    maximum: int | None = None
    minimum: int | None = None
    floor: str = ""
    value_type: str = ""
    choices: tuple[str, ...] = ()
    #: What applies while the organisation has stored nothing.
    default: int | None = None


# A numeric setting exists only where the platform states the number.
# max_characters on the instance entity is per server. The example value 500
# is not declared here.
SETTINGS: tuple[Setting, ...] = (
    Setting(
        "mastodon.contact.email",
        Bilingual("Monitored contact address", "عنوان التواصل المراقب"),
        "Plain text the organisation types. No maximum. Validated as an email.",
        value_type="email",
    ),
    Setting(
        "mastodon.rate.max_per_5_min",
        Bilingual("Requests per five minutes", "الطلبات كل خمس دقائق"),
        "Default hardcoded limit: 300 requests in 5 minutes, per account and "
        "per IP. A server may be lower. The profile cannot set a higher number. "
        "https://docs.joinmastodon.org/api/rate-limits/ Read 18 December 2026.",
        maximum=RATE_MAX,
        default=RATE_MAX,
    ),
    Setting(
        "mastodon.account.bot",
        Bilingual("Bot flag", "وسم الحساب الآلي"),
        "Store the text true after the account bot flag is set. No maximum. "
        "The floor refuses any other value, including a missing read. "
        "https://docs.joinmastodon.org/methods/accounts/ Read 18 December 2026.",
    ),
    Setting(
        "mastodon.server.rules_ack",
        Bilingual("Server rules acknowledgement", "إقرار قواعد الخادم"),
        "Plain text the organisation types after it reads that server's rules. "
        "No maximum. Empty refuses. "
        "https://docs.joinmastodon.org/methods/instance/ Read 18 December 2026.",
    ),
)
