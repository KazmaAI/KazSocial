"""What a profile is, and the rows applying one writes.

``profile_installs`` records which profile and version an organisation applied.
``profile_modules`` and ``profile_options`` are the organisation's own choices
after that, and it can change them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from kazmax.kernel.errors import KazmaXError
from kazmax.kernel.i18n import Bilingual


@dataclass(frozen=True, slots=True)
class Notice:
    """A notice shown before install, in English and Arabic."""

    text: Bilingual
    source: str = ""


@dataclass(frozen=True, slots=True)
class Profile:
    """One profile, loaded from ``profiles/<id>.toml`` or built in a test."""

    id: str
    title: Bilingual
    version: str
    extends: str = ""
    modules: tuple[str, ...] = ()
    options_on: tuple[str, ...] = ()
    options_off: tuple[str, ...] = ()
    settings: tuple[tuple[str, object], ...] = ()
    notices: tuple[Notice, ...] = ()


@dataclass(frozen=True, slots=True)
class ProfileProblem:
    """One reason a profile is refused. ``code`` is stable. ``message`` is both languages."""

    code: str
    message: Bilingual


class ProfileRefused(KazmaXError):
    """A profile was refused before anything was written."""

    code = "profile_refused"

    def __init__(self, problem: ProfileProblem) -> None:
        super().__init__(f"{problem.message.en} {problem.message.ar}")
        self.problem = problem


@dataclass(frozen=True, slots=True)
class Resolved:
    """The set a profile applies: modules it names, plus what those require, plus floors."""

    id: str
    version: str
    modules: tuple[str, ...]
    options_on: tuple[str, ...]
    options_off: tuple[str, ...]
    settings: tuple[tuple[str, object], ...]
    notices: tuple[Notice, ...]


@dataclass(frozen=True, slots=True)
class ProfileInstall:
    """``profile_installs``: the profile and version an organisation applied."""

    id: UUID
    tenant_id: UUID
    profile_id: str
    profile_version: str
    applied_at: datetime


@dataclass(frozen=True, slots=True)
class ProfileModule:
    """``profile_modules``: a module the organisation has on or off."""

    id: UUID
    tenant_id: UUID
    module_id: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class ProfileOption:
    """``profile_options``: an option the organisation has on or off."""

    id: UUID
    tenant_id: UUID
    option_id: str
    enabled: bool
