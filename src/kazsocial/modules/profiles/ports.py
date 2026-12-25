"""What a profile is, and the rows applying one writes.

``profile_installs`` records which profile and version an organisation applied.
``profile_modules`` and ``profile_options`` are the organisation's own choices
after that, and it can change them. A floor is not one of those rows.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from kazsocial.kernel.base import Port
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import KazSocialError, RefusedBeforeEffect
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.registry import RegistryKind


@dataclass(frozen=True, slots=True)
class Notice:
    """A notice shown before install, in English and Arabic."""

    text: Bilingual
    source: str = ""
    #: Empty for a notice the profile wrote. ``option_not_wired`` for a stub.
    code: str = ""
    #: The day the platform's terms were read, "no" when they were not, or empty
    #: for a notice that does not speak of them.
    terms_read: str = ""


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


class ProfileRefused(KazSocialError):
    """A profile was refused before anything was written."""

    code = "profile_refused"

    def __init__(self, problem: ProfileProblem) -> None:
        super().__init__(f"{problem.message.en} {problem.message.ar}")
        self.problem = problem


#: What a setting can hold. None: nothing is stored and no default is declared.
SettingValue = bool | int | str | None


class SettingRefused(RefusedBeforeEffect):
    """A setting could not be answered, so nothing is allowed on the strength of it.

    ``reason`` is ``setting_unknown``, ``setting_other_module``,
    ``setting_outside_bounds`` or ``setting_unreadable``.
    """

    def __init__(self, problem: Bilingual, *, reason: str) -> None:
        super().__init__(f"{problem.en} {problem.ar}", reason=reason)


class SettingReader(Port):
    """An organisation's applied settings, as one module may read them.

    An adapter finds it in ``config["settings"]``; a service is given one.
    """

    @abstractmethod
    async def value(self, ctx: Context, setting_id: str) -> SettingValue:
        """What applies to ``ctx``'s organisation for ``setting_id``.

        The stored value, or the declared default when none is stored (None
        when the setting declares no default). Every call reads storage.

        Raises :class:`SettingRefused` for an id that is not declared or that
        this module may not read, for a value outside the declared bounds or
        type, and for a read that failed. It never answers a default in place
        of a value it could not read.
        """


class SettingChanger(Port):
    """Changes one setting of an organisation after its profile is applied."""

    @abstractmethod
    async def change(
        self, ctx: Context, setting_id: str, value: SettingValue, *, workspace_id=None
    ) -> None:
        """Store *value* for the organisation in ``ctx`` (or one of its workspaces),
        or refuse and write nothing.

        The actor is a member who holds ``settings.manage``
        (:class:`NotPermitted` otherwise). :class:`ProfileRefused` for an id
        that is not declared, a value outside its type or floor, a value looser
        than the applied profile sets, and an organisation with no profile. The
        change is audited with the old and the new value.
        """

    @abstractmethod
    async def change_many(self, ctx: Context, changes: Mapping[str, SettingValue]) -> None:
        """:meth:`change` for several of the organisation's settings: one refusal writes none."""


@dataclass(frozen=True, slots=True)
class Resolved:
    """The set a profile applies: modules it names, plus what those require.

    ``options_on`` is the effective set, including the floors of enabled modules.
    ``stored_options`` is what is written. Floors are not rows.
    ``unresolved`` names options an upgrade could not classify. They stay off
    until a deliberate choice turns one on.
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
    unresolved: tuple[str, ...] = ()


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
    off, ``removal`` when ``remove_module`` did, and ``unresolved`` when an
    upgrade could not tell those apart. ``removed_with`` names the module.
    The columns are added in migrations 0008 and 0012 and are not fields
    here, because the record check reads the original ``create table`` body.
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
class ProfileModuleCatalog:
    """``profile_module_catalog``: an option, input, network, profile or member of a module.

    Not an organisation's row. ``install_rules`` fills it. Addition and removal
    check the caller's lists against it.
    """

    id: UUID
    module_id: str
    kind: str
    entry_id: str
    profile_id: str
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


def module_of(registries: object, option_id: str) -> str | None:
    """The module that declares *option_id*, when the registries know it."""
    if registries is None or not option_id:
        return None
    for entry in getattr(registries, "entries", ()):
        if entry.kind is RegistryKind.OPTIONS and entry.id == option_id:
            return entry.module
    return None


def option_for_action(registries: object, action: str) -> str | None:
    """The one option that declares *action*. None when there is not exactly one.

    Notes are not read. Two options for one action is closed, the same as none.
    """
    if registries is None or not action:
        return None
    found: str | None = None
    for entry in getattr(registries, "entries", ()):
        if entry.kind is not RegistryKind.OPTIONS:
            continue
        declared = getattr(entry.value, "action", "") or ""
        if declared != action:
            continue
        if found is not None:
            return None
        found = entry.id
    return found


async def operation_open_in(
    session: object, ctx: object, module_id: str, *option_ids: str,
) -> bool:
    """True when *module_id* is enabled and each option is enabled, in *session*.

    The caller's own transaction reads it, so a removal that commits first is
    seen by the write it would otherwise race. It takes the profile lock
    shared before reading (``kazsocial_profile_read_lock``): a profile change
    takes it exclusively, so a removal either commits before this read or
    waits for this transaction, never slips between the read and the write.
    The query stays in this module, which owns the tables.
    """
    await session.fetch_value(  # type: ignore[attr-defined]
        "select kazsocial_profile_read_lock(%s)",
        (ctx.tenant_id,),
    )
    module = await session.fetch_value(  # type: ignore[attr-defined]
        "select enabled from profile_modules where tenant_id = %s and module_id = %s",
        (ctx.tenant_id, module_id),
    )
    if module is not True:
        return False
    for option_id in option_ids:
        enabled = await session.fetch_value(  # type: ignore[attr-defined]
            "select kazsocial_option_enabled(%s, %s)",
            (ctx.tenant_id, option_id),
        )
        if enabled is not True:
            return False
    return True


async def option_off(database: object, ctx: object, option_id: str) -> bool:
    """True when the profile or the organisation switched *option_id* off.

    For an option that works unless it was switched off: an option no row
    names is not off. A read error raises.
    """
    async def work(session):
        return await session.fetch_value(  # type: ignore[attr-defined]
            "select exists (select 1 from profile_options "
            "where tenant_id = %s and option_id = %s and not enabled)",
            (ctx.tenant_id, option_id))  # type: ignore[attr-defined]

    return await database.transaction(ctx, work) is True  # type: ignore[attr-defined]


async def option_on(database: object, ctx: object, option_id: str) -> bool:
    """True when the organisation has *option_id* on, a floor of its profile included.

    For a rule that restricts: it reads the option alone, whatever its module.
    A read error raises.
    """
    async def work(session):
        return await session.fetch_value(  # type: ignore[attr-defined]
            "select kazsocial_option_enabled(%s, %s)",
            (ctx.tenant_id, option_id))  # type: ignore[attr-defined]

    return await database.transaction(ctx, work) is True  # type: ignore[attr-defined]


async def operation_open(database: object, ctx: object, module_id: str, *option_ids: str) -> bool:
    """True when *module_id* is enabled and each option is enabled.

    A missing row is closed. ``kept_floors`` does not keep the module
    operational: floors still answer through ``kazsocial_option_enabled``, and
    this check does not.

    False means closed: the rows were read and they do not open it. A read
    error raises, because "could not tell" is not "closed": a caller that took
    it for closed would discard work that was never handled. A caller that is
    about to send treats the raise as a refusal to send.
    """
    if database is None or not module_id:
        return False

    async def work(session):
        return await operation_open_in(session, ctx, module_id, *option_ids)

    return bool(await database.transaction(ctx, work))  # type: ignore[attr-defined]
