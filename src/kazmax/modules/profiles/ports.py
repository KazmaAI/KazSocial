"""What a profile is, and the rows applying one writes.

``profile_installs`` records which profile and version an organisation applied.
``profile_modules`` and ``profile_options`` are the organisation's own choices
after that, and it can change them. A floor is not one of those rows.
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
    #: Setting ids the installer must supply. The profile does not invent the value.
    inputs: tuple[str, ...] = ()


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
    """The set a profile applies: modules it names, plus what those require.

    ``options_on`` is the effective set, including the floors of enabled modules.
    ``stored_options`` is what is written. Floors are not rows.
    """

    id: str
    version: str
    modules: tuple[str, ...]
    options_on: tuple[str, ...]
    stored_options: tuple[str, ...]
    options_off: tuple[str, ...]
    settings: tuple[tuple[str, object], ...]
    notices: tuple[Notice, ...]
    inputs: tuple[str, ...] = ()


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
    """``profile_modules``: a module the organisation has on or off.

    ``kept_floors`` is set by ``remove_module`` so that module's floors still
    apply, and so a later ``add_module`` can tell that removal from an
    organisation's own off. Turning the module on clears it. The column is
    added in migration 0007 and is not a field here, because the record
    check reads the original ``create table`` body.
    """

    id: UUID
    tenant_id: UUID
    module_id: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class ProfileOption:
    """``profile_options``: an option the organisation has on or off.

    ``off_cause`` is ``organisation`` when the organisation turned the option
    off, and ``removal`` when ``remove_module`` did. ``removed_with`` names
    that module. Both are added in migration 0008 and are not fields here,
    because the record check reads the original ``create table`` body.
    """

    id: UUID
    tenant_id: UUID
    option_id: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class ProfileLock:
    """``profile_locks``: a floor or a held option. Not an organisation's row."""

    id: UUID
    entry_id: str
    module_id: str
    kind: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ProfileModuleRequire:
    """``profile_module_requires``: one module requires another."""

    id: UUID
    module_id: str
    requires_id: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class SettingBound:
    """``setting_bounds``: the numeric floor of one setting."""

    id: UUID
    key: str
    minimum: int | None
    maximum: int | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ProfileReset:
    """``profile_resets``: the profile, version and choices a reset replaced."""

    id: UUID
    tenant_id: UUID
    previous_profile_id: str
    previous_version: str
    choices: dict[str, object]
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class PublicAction:
    """``public_actions``: an action kind that is public. Not an organisation's row."""

    id: UUID
    action_id: str
    module_id: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ProfileRuleInstall:
    """``profile_rule_installs``: the one row that records an install of the rules."""

    id: UUID
    installed_at: datetime
    digest: str
    modules: list[object]
    single: bool
    created_at: datetime
    updated_at: datetime
