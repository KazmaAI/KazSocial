"""English and Arabic are equals: every enum the intelligence ports show to people has both titles.

Also holds memory's sensitive traits to the privacy area's list, so the two
never drift (one answer per decision).
"""

from __future__ import annotations

import importlib
import inspect
from enum import StrEnum
from types import ModuleType

import pytest
from conftest import contract_module

from kazsocial.kernel.i18n import Bilingual
from kazsocial.modules.memory.ports import MatchForm, SensitiveTrait

PORT_MODULES = ("agent", "behaviour", "memory", "knowledge", "models", "tools", "moderation", "analytics",
                "evals")


def title_problems(module: ModuleType) -> list[str]:
    """Enums of *module* without a title table, members without a title, and titles that are copies."""
    titles = getattr(module, "ENUM_TITLES", None)
    if titles is None:
        return [f"{module.__name__}: no ENUM_TITLES"]
    out = []
    for name, obj in vars(module).items():
        if inspect.isclass(obj) and issubclass(obj, StrEnum) and obj.__module__ == module.__name__:
            table = titles.get(obj)
            if table is None:
                out.append(f"{name}: no titles")
                continue
            for member in obj:
                title = table.get(member)
                if not isinstance(title, Bilingual):
                    out.append(f"{name}.{member.name}: no title")
                elif title.ar == title.en:
                    out.append(f"{name}.{member.name}: the Arabic title copies the English one")
    return out


@pytest.mark.parametrize("name", PORT_MODULES)
def test_every_enum_is_titled_in_both_languages(name: str) -> None:
    assert title_problems(importlib.import_module(contract_module(name))) == []


def test_title_check_catches_missing_titles() -> None:
    class Colour(StrEnum):
        RED = "red"
        BLUE = "blue"

    class Size(StrEnum):
        BIG = "big"

    sample = ModuleType("sample")
    Colour.__module__ = Size.__module__ = "sample"
    sample.Colour, sample.Size = Colour, Size
    sample.ENUM_TITLES = {Colour: {Colour.RED: Bilingual("Red", "أحمر")}}
    assert title_problems(sample) == ["Colour.BLUE: no title", "Size: no titles"]
    assert title_problems(ModuleType("bare")) == ["bare: no ENUM_TITLES"]


def test_sensitive_traits_cover_the_privacy_list() -> None:
    privacy = importlib.import_module("kazsocial.modules.privacy.ports")
    names = {trait.value for trait in SensitiveTrait}
    assert sorted(set(privacy.SENSITIVE_CATEGORIES) - names) == []


def test_forget_forms_start_with_the_exact_form() -> None:
    """Forgetting by text reaches only the exact form unless a person chooses more (the prefix trap)."""
    assert list(MatchForm)[0] is MatchForm.EXACT
