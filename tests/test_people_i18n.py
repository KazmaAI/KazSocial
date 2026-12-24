"""People part: the message catalogue, plurals, digits, language choice, direction and contrast.

Every error code a person or an API caller can be shown has a message in both
languages: the test imports every module of ``kazsocial`` and walks every
``KazSocialError`` subclass defined there, so a new error anywhere is caught.
"""

from __future__ import annotations

import importlib
import pkgutil
import re
import string

import pytest

import kazsocial
from kazsocial.kernel.errors import KazSocialError
from kazsocial.kernel.i18n import Direction, Locale, NumeralSystem
from kazsocial.modules.i18n.services.bidi import isolate, strip_controls
from kazsocial.modules.i18n.services.catalog import MESSAGES, PLURALS, message
from kazsocial.modules.i18n.services.locales import FUTURE_LOCALES
from kazsocial.modules.i18n.services.negotiation import negotiate, parse_accept_language
from kazsocial.modules.i18n.services.numerals import to_numerals, to_western
from kazsocial.modules.i18n.services.plurals import (
    PluralCategory, PluralText, arabic, english, plural_category,
)
from kazsocial.ui.accessibility import contrast_ratio

C = PluralCategory


def _placeholders(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def error_classes() -> dict[str, list[str]]:
    """Every KazSocialError subclass defined anywhere in kazsocial, by code, after importing every module."""
    for info in pkgutil.walk_packages(kazsocial.__path__, prefix="kazsocial."):
        importlib.import_module(info.name)
    out: dict[str, list[str]] = {}
    stack = [KazSocialError]
    while stack:
        cls = stack.pop()
        if cls.__module__.startswith("kazsocial."):
            out.setdefault(cls.code, []).append(f"{cls.__module__}.{cls.__qualname__}")
        stack.extend(cls.__subclasses__())
    return out


def missing_messages(codes: dict[str, list[str]], messages: dict[str, object]) -> list[str]:
    """The codes with no ``error.<code>`` message, with the classes that raise them."""
    return [
        f"{code} ({', '.join(where)})"
        for code, where in sorted(codes.items())
        if f"error.{code}" not in messages
    ]


def test_every_error_code_in_kazsocial_has_a_message() -> None:
    codes = error_classes()
    assert {"not_wired", "not_permitted", "kill_switch_engaged", "unknown_outcome"} <= set(codes)
    assert missing_messages(codes, MESSAGES) == []


def test_missing_messages_negative_control() -> None:
    sample = {"not_wired": ["kazsocial.kernel.errors.NotWired"], "made_up": ["kazsocial.sample.MadeUp"]}
    assert missing_messages(sample, MESSAGES) == ["made_up (kazsocial.sample.MadeUp)"]


def test_message_keys_and_placeholders() -> None:
    key = re.compile(r"[a-z][a-z0-9_]*(\.[a-z0-9_]+)+")
    for name, text in MESSAGES.items():
        assert key.fullmatch(name), name
        assert _placeholders(text.en) == _placeholders(text.ar), name


def test_placeholder_check_negative_control() -> None:
    assert _placeholders("Approved by {name}") != _placeholders("اعتمده")


def test_common_buttons_exist() -> None:
    for name in ("approve", "reject", "request_changes", "cancel", "save", "confirm", "sign_in", "stop_all"):
        assert f"button.{name}" in MESSAGES


def test_message_fills_and_overrides() -> None:
    assert message("card.approved_by", Locale.EN, name="Sara") == "Approved by Sara"
    assert message("card.approved_by", Locale.AR, name="سارة") == "اعتمده سارة"
    from kazsocial.kernel.i18n import Bilingual

    overrides = {"button.approve": Bilingual("Endorse", "اعتماد نهائي")}
    assert message("button.approve", Locale.AR, overrides) == "اعتماد نهائي"


@pytest.mark.parametrize(
    ("n", "category"),
    [(0, C.ZERO), (1, C.ONE), (2, C.TWO), (3, C.FEW), (10, C.FEW), (11, C.MANY), (99, C.MANY), (100, C.OTHER),
     (101, C.OTHER), (102, C.OTHER), (103, C.FEW), (111, C.MANY), (1000, C.OTHER), (1.5, C.OTHER)],
)
def test_arabic_plural_categories(n: float, category: PluralCategory) -> None:
    assert plural_category(n, Locale.AR) is category


def test_english_plural_categories() -> None:
    assert plural_category(1, Locale.EN) is C.ONE
    assert plural_category(0, Locale.EN) is C.OTHER
    assert plural_category(2, Locale.EN) is C.OTHER


def test_plural_texts_have_every_form() -> None:
    for name, text in PLURALS.items():
        assert set(text.ar) == set(PluralCategory), name
        assert set(text.en) == {C.ONE, C.OTHER}, name
    minutes = PLURALS["duration.minutes"]
    assert minutes.text(2, Locale.AR) == "دقيقتين"
    assert minutes.text(5, Locale.AR).format(n=5) == "5 دقائق"
    assert minutes.text(11, Locale.AR).format(n=11) == "11 دقيقة"


def test_plural_text_refuses_missing_forms() -> None:
    with pytest.raises(ValueError):
        PluralText(english("a", "b"), {C.ONE: "واحد", C.OTHER: "غير ذلك"})
    PluralText(english("a", "b"), arabic("ص", "و", "ث", "ق", "ك", "غ"))


def test_numerals() -> None:
    assert to_numerals("2026-12-10", NumeralSystem.ARABIC_INDIC) == "٢٠٢٦-١٢-١٠"
    assert to_numerals("٢٠٢٦", NumeralSystem.LATIN) == "2026"
    assert to_numerals("12", NumeralSystem.EXTENDED_ARABIC_INDIC) == "۱۲"
    assert to_western("رقم ٤٢ و۷") == "رقم 42 و7"


def test_language_negotiation() -> None:
    assert negotiate("ar-KW,ar;q=0.9,en;q=0.8") is Locale.AR
    assert negotiate("fr-FR,fr;q=0.9,en;q=0.5") is Locale.EN
    assert negotiate("fr-FR") is Locale.EN
    assert negotiate("fr-FR", default=Locale.AR) is Locale.AR
    assert negotiate("en", preferred=Locale.AR) is Locale.AR
    assert negotiate("en", hint=Locale.AR) is Locale.AR
    assert negotiate("en;q=0, ar;q=0.1") is Locale.AR
    assert parse_accept_language("") == []


def test_bidi() -> None:
    assert isolate("@kazsocial").startswith("⁨") and isolate("@kazsocial").endswith("⁩")
    assert strip_controls("abc‮def⁦x⁩") == "abcdefx"


def test_future_locales() -> None:
    tags = [loc.tag for loc in FUTURE_LOCALES]
    assert len(tags) == len(set(tags))
    assert {"ur", "fa"} <= {loc.tag for loc in FUTURE_LOCALES if loc.direction is Direction.RTL}
    assert "en" not in tags and "ar" not in tags


def test_contrast_ratio() -> None:
    assert round(contrast_ratio("#000000", "#ffffff"), 1) == 21.0
    assert round(contrast_ratio("#777777", "#777777"), 1) == 1.0
    assert contrast_ratio("#767676", "#ffffff") >= 4.5
    with pytest.raises(ValueError):
        contrast_ratio("#fff", "#000000")
