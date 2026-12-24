"""Languages KazSocial can add later, each one option (``i18n.locale.<tag>``).

Adding a language means a catalogue translation, its plural rules, and the
tests that run in English and Arabic today running in it too. English and
Arabic are built in (``i18n.locale.en``, ``i18n.locale.ar``).
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.i18n import Direction


@dataclass(frozen=True, slots=True)
class FutureLocale:
    tag: str  # BCP 47
    title: B
    direction: Direction = Direction.LTR

    @property
    def option_id(self) -> str:
        return f"i18n.locale.{self.tag}"


L = FutureLocale
RTL = Direction.RTL


class FutureLocales:
    """Every language that may follow, by tag."""

    fr = L("fr", B("French", "الفرنسية"))
    es = L("es", B("Spanish", "الإسبانية"))
    de = L("de", B("German", "الألمانية"))
    pt = L("pt", B("Portuguese", "البرتغالية"))
    tr = L("tr", B("Turkish", "التركية"))
    ru = L("ru", B("Russian", "الروسية"))
    zh = L("zh", B("Chinese", "الصينية"))
    hi = L("hi", B("Hindi", "الهندية"))
    bn = L("bn", B("Bengali", "البنغالية"))
    ur = L("ur", B("Urdu", "الأردية"), RTL)
    fa = L("fa", B("Persian", "الفارسية"), RTL)
    ckb = L("ckb", B("Kurdish (Sorani)", "الكردية (السورانية)"), RTL)
    id = L("id", B("Indonesian", "الإندونيسية"))
    ms = L("ms", B("Malay", "الملايوية"))
    sw = L("sw", B("Swahili", "السواحيلية"))
    fil = L("fil", B("Filipino", "الفلبينية"))


#: Every future language.
FUTURE_LOCALES: tuple[FutureLocale, ...] = tuple(
    v for v in vars(FutureLocales).values() if isinstance(v, FutureLocale)
)
