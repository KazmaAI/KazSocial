"""Drive a module through the runtime registry, the dispatcher and intake.

The arguments are the port's own types, with realistic values. A module cannot
recognise the check by a stand-in type. A result that is not the port's result
is a problem. ``NotWired`` from a method that is not wired is not. A wired
method has to finish: an exception names the action and the method.
"""

from __future__ import annotations

import asyncio
import inspect
import re
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from kazsocial.kernel.callguard import writes
from kazsocial.kernel.diagnostics import note as coded
from kazsocial.kernel.loader import ModuleInfo
from kazsocial.options.gates import (
    UNAVAILABLE_TEMPLATE, StandInSettings, _other_secret, _signed_fixture, _stand_in_person,
    CallLog, counted, lent_stand_ins, raised_at, recorded_answer, stand_in_for_http,
    unobserved_sentence, wired_failure, _fixtures_of,
)
from kazsocial.testing.support import interaction_kinds

_TEXTS = ("Hello from the harbour.", "The evening ferry is late.")
_CURSORS = ("harbour-cursor", "ferry-cursor")
#: What the last check could not prove about each network's first poll, and
#: about its signed webhook.
_first_poll_notes: dict[str, str] = {}
_webhook_notes: dict[str, str] = {}
_repeat_notes: dict[str, str] = {}
# The names the dispatcher passes for each role. The same count is not the same
# call: person passes a person id where reply expects a post id, and external
# passes an id where publish expects content.
_ROLE_NAMES = {
    "in_reply_to": ("ctx", "permit", "account_id", "in_reply_to_external_id", "content"),
    "person": ("ctx", "permit", "account_id", "external_user_id", "content"),
    "conversation": ("ctx", "permit", "account_id", "conversation_external_id", "content"),
    "new": ("ctx", "permit", "account_id", "content"),
    "external": ("ctx", "permit", "account_id", "external_id"),
}
#: What every module is sent when it declares no address of its own.
_ACCOUNT = "harbour-account"
_PERSON = "person-harbour"
_THREAD = "thread-harbour"


def _binds(fn: object, arguments: tuple[object, ...]) -> bool:
    """Whether *arguments* match *fn*. The decision is the signature, not an error's text."""
    try:
        inspect.signature(fn).bind(*arguments)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return True


def _plain(value: object) -> str:
    """One declared address: a non-blank string with no surrounding space, or empty."""
    if isinstance(value, str) and value.strip() and value == value.strip():
        return value
    return ""


def _declared_address(package: str) -> str:
    """``fixtures.ADDRESS``, the one made-up address a module may declare."""
    declared = getattr(_fixtures_of(package), "ADDRESS", None)
    return _plain(declared)


def _signed_account(package: str) -> str:
    """The account ``fixtures.SIGNED_WEBHOOK`` already names, or empty."""
    fixture = getattr(_fixtures_of(package), "SIGNED_WEBHOOK", None)
    if not isinstance(fixture, dict):
        return ""
    return _plain(fixture.get("external_account_id"))


def _sent_ids(package: str, roles: set[str]) -> tuple[str, str, str]:
    """The account, person and conversation this module is sent.

    A module that declares no address gets the same three every module is
    checked with. One declared address fills the single role the module
    addresses, and the account is the one its signed fixture names. One
    address never fills two roles: they would no longer be distinct.
    """
    address = _declared_address(package)
    account, person, thread = _ACCOUNT, _PERSON, _THREAD
    if not address:
        return account, person, thread
    named = _signed_account(package)
    if named:
        account = named
    if "person" in roles and "conversation" not in roles:
        person = address
    elif "conversation" in roles and "person" not in roles:
        thread = address
    return account, person, thread


def _send_from(adapter: object, account: object) -> None:
    """The lent store returns *account* when its platform id is not the default.

    A module that declares none keeps the stand-in account, as it does today.
    """
    if getattr(account, "external_id", "") == _ACCOUNT:
        return
    config = getattr(adapter, "config", None)
    store = config.get("store") if isinstance(config, dict) else None
    if store is None or not hasattr(store, "get_account"):
        return

    async def get_account(ctx: object, account_id: object) -> object:
        del ctx, account_id
        return account

    store.get_account = get_account  # type: ignore[attr-defined]


def _role_fits(role: str, names: tuple[str, ...]) -> bool:
    """Whether a method with these parameters can play *role*.

    ``NetworkPort.send_private`` names its address ``conversation_external_id``,
    and an adapter binds the role it addresses: the stored thread, or the
    person. So ``person`` also fits that signature. It never fits a post id.
    """
    if names == _ROLE_NAMES.get(role):
        return True
    return role == "person" and names == _ROLE_NAMES["conversation"]


class _Http:
    """A client that never opens a socket. The adapter may call it, and each call is counted."""

    def __init__(self, calls: list[object] | None = None, package: str = "") -> None:
        self.calls = CallLog() if calls is None else calls
        self._package = package

    async def request(self, ctx: object, request: object) -> object:
        del ctx
        self.calls.append(request)
        return recorded_answer(self._package, b'{"items":[],"external_id":"harbour-1"}')


def _config(calls: list[object] | None = None, package: str = "") -> dict[str, object]:
    return {
        "http": _Http(calls, package),
        "base_url": "http://127.0.0.1",
        "allow_private": True,
        "now": 1_700_000_000,
        "timeout_s": 10.0,
    }


class _StandInSettings(StandInSettings):
    """The check's reader over every installed module's declared settings."""

    def __init__(self, modules: Sequence[ModuleInfo]) -> None:
        super().__init__(module.package for module in modules)


async def _also_strict(reader: object, drive: object) -> None:
    """Run *drive* at the defaults, then again at the strictest bounded values."""
    await drive()  # type: ignore[operator]
    if not getattr(reader, "has_bounds", lambda: False)():
        return
    use = getattr(reader, "use_strictest", None)
    if not callable(use):
        return
    use()
    await drive()  # type: ignore[operator]


def _take_double(
    config: dict[str, object], key: str, value: object, calls: list[object],
) -> None:
    """Add what ``for_check`` supplies. Its ``http`` takes the check's client's place."""
    for held in config.values():
        if getattr(held, "_inner", None) is value:
            value = held  # already wrapped under another key
            break
    if key == "http" and isinstance(config.get(key), _Http):
        config[key] = value if value is config[key] else stand_in_for_http(value, calls)
    elif config.setdefault(key, value) is value:
        config[key] = counted(value, calls)
    else:
        return
    for other, held in config.items():
        if held is value:
            config[other] = config[key]


def _config_for(
    modules: Sequence[ModuleInfo], reader: object | None = None,
    calls: list[object] | None = None, checked: ModuleInfo | None = None,
) -> dict[str, object]:
    """The recording client and reader, plus what the checked module supplies.

    An adapter offers ``for_check``. The check keeps its own client and reader
    and fills only the keys the module adds, such as its simulator. With
    *checked*, only that module's doubles are used: another module's database
    or vault does not change what this one is checked against.
    """
    from kazsocial.modules.channels.ports import ChannelPort
    from kazsocial.modules.conversations.ports import NetworkPort
    from kazsocial.testing.support import adapter_subclasses

    calls = CallLog() if calls is None else calls
    config = _config(calls, "" if checked is None else checked.package)
    config["settings"] = reader if reader is not None else _StandInSettings(modules)
    for module in modules if checked is None else (checked,):
        for port in (NetworkPort, ChannelPort):
            for cls in adapter_subclasses(module, port):
                supply = getattr(cls, "for_check", None)
                if not callable(supply):
                    continue
                found = supply()
                if not isinstance(found, dict):
                    continue
                for key, value in found.items():
                    _take_double(config, key, value, calls)
    for module in modules if checked is None else (checked,):
        for port in (NetworkPort, ChannelPort):
            for cls in adapter_subclasses(module, port):
                for key, value in lent_stand_ins(cls).items():
                    config.setdefault(key, value)
    return config


class _Database:
    """Says the module and its option are on. No real database."""

    async def transaction(self, ctx: object, work: object) -> object:
        del ctx

        class _Session:
            async def fetch_value(self, sql: str, args: object) -> bool:
                del sql, args
                return True

        return await work(_Session())  # type: ignore[operator]


class _Guard:
    """Calls the real adapter and records a result that is not the port's."""

    def __init__(self, inner: object, module_id: str, sink: list[str], actions: set[str]) -> None:
        self._inner = inner
        self._module_id = module_id
        self._sink = sink
        self._actions = actions
        #: Set while a call with a permit that does not cover it is expected to refuse.
        self.refusing = ""

    def __getattr__(self, name: str) -> object:
        value = getattr(self._inner, name)
        if not inspect.iscoroutinefunction(value):
            return value

        async def call(*args: object, **kwargs: object) -> object:
            result = await value(*args, **kwargs)
            if self.refusing:
                from kazsocial.kernel.effects import EffectResult, Outcome

                if not (isinstance(result, EffectResult) and result.outcome is Outcome.REFUSED):
                    self._note(
                        f"{name} accepted a permit that does not cover the call ({self.refusing})",
                        "accepted_a_permit_that_does_not_cover",
                    )
            self._check(name, result)
            return result

        return call

    def _check(self, name: str, result: object) -> None:
        from kazsocial.kernel.effects import EffectResult
        from kazsocial.modules.conversations.ports import FetchResult, ReceivedInteraction

        if name == "fetch_new":
            if not isinstance(result, FetchResult):
                self._note(
                    f"{name} returned {type(result).__name__}, not FetchResult",
                    "not_fetchresult",
                )
            elif any(not isinstance(item, ReceivedInteraction) for item in result.interactions):
                self._note(
                    f"{name} returned {type(result).__name__}, not FetchResult",
                    "not_fetchresult",
                )
            return
        if name in {"receive", "conversation"}:
            if not isinstance(result, tuple) or any(
                not isinstance(item, ReceivedInteraction) for item in result
            ):
                self._note(
                    f"{name} returned {type(result).__name__}, not the port result",
                    "a_wired_method_returned",
                )
            return
        if name in self._actions:
            if not isinstance(result, EffectResult):
                self._note(
                    f"{name} returned {type(result).__name__}, not EffectResult",
                    "not_effectresult",
                )

    def _note(self, text: str, code: str) -> None:
        item = coded(code, f"{self._module_id}: {text}")
        if item not in self._sink:
            self._sink.append(item)


class _Watched:
    """The adapter as it is, keeping what receive returned. Nothing is assigned on it."""

    def __init__(self, inner: object, seen: list) -> None:
        self._inner = inner
        self._seen = seen

    def __getattr__(self, name: str) -> object:
        value = getattr(self._inner, name)
        if name != "receive":
            return value

        async def receive(headers: object, body: bytes) -> object:
            found = await value(headers, body)
            if isinstance(found, (tuple, list)):
                self._seen.extend(found)
            return found

        return receive


class _Registry:
    def __init__(self, inner: object, guarded: dict[str, _Guard]) -> None:
        self._inner = inner
        self._guarded = guarded

    def network(self, network_id: str) -> object:
        found = self._inner.network(network_id)  # type: ignore[attr-defined]
        return self._guarded.get(str(network_id), found)

    def channel(self, channel_id: str) -> object:
        return self._inner.channel(channel_id)  # type: ignore[attr-defined]

    def binding(self, network_id: str, action: str) -> tuple[str, str]:
        return self._inner.binding(network_id, action)  # type: ignore[attr-defined]

    def intake(self, network_id: str) -> str:
        return self._inner.intake(network_id)  # type: ignore[attr-defined]


def _built(
    installed: Sequence[ModuleInfo], checked: ModuleInfo,
) -> tuple[object, object, object, list] | str:
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.kernel.registry import build_registries
    from kazsocial.modules.runtime.services.registry import build_registry

    modules = tuple(installed)
    reader = _StandInSettings(modules)
    calls = CallLog()
    try:
        registries = build_registries(modules)
        registry = build_registry(modules, registries, _config_for(modules, reader, calls, checked))
    except ConfigError as exc:
        return str(exc)
    _give_reader(registries, registry, reader)
    return registries, registry, reader, calls


def _give_reader(registries: object, registry: object, reader: object) -> None:
    """With a database, the runtime builds its own reader. The check's stays.

    A module's ``for_check`` database is a double, and the check tries the
    strictest values through this one reader.
    """
    for entry in registries.entries:  # type: ignore[attr-defined]
        for find in (registry.network, registry.channel):  # type: ignore[attr-defined]
            try:
                adapter = find(entry.id)
            except Exception:  # noqa: BLE001 - not an adapter's id
                continue
            config = getattr(adapter, "config", None)
            if isinstance(config, dict):
                config["settings"] = reader


def channel_runtime_problems(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    """Each channel option of *module* is the adapter the runtime reaches."""
    from kazsocial.kernel.registry import RegistryKind
    from kazsocial.modules.channels.ports import ChannelPort

    built = _built(installed, module)
    if isinstance(built, str):
        return [coded("registry_refused", f"{module.id}: {built}")]
    registries, registry, _reader, _calls = built
    out: list[str] = []
    for entry in registries.entries:  # type: ignore[attr-defined]
        if entry.kind is not RegistryKind.OPTIONS or entry.module != module.id:
            continue
        anchor = getattr(entry.value, "anchor", "")
        cls = _load_anchor(anchor)
        if not isinstance(cls, type) or not issubclass(cls, ChannelPort):
            continue
        try:
            adapter = registry.channel(entry.id)  # type: ignore[attr-defined]
        except Exception as exc:  # ConfigError, and a loader error
            out.append(coded(
                "no_adapter_is_reachable",
                f"{module.id}: no adapter is reachable for {entry.id} ({exc})",
            ))
            continue
        option_id = getattr(adapter, "option_id", "")
        if option_id != entry.id:
            out.append(coded("adapter_option",
            f"{module.id}: adapter option {option_id} is not {entry.id}"))
    return out


def network_runtime_problems(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    """The runtime can bind this network, and a returned value has the port's type."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(_network_runtime(module, installed))
    finally:
        loop.close()


async def _network_runtime(module: ModuleInfo, installed: Sequence[ModuleInfo]) -> list[str]:
    from kazsocial.kernel.errors import ConfigError
    from kazsocial.kernel.registry import RegistryKind

    built = _built(installed, module)
    if isinstance(built, str):
        return [coded("registry_refused", f"{module.id}: {built}")]
    registries, registry, reader, calls = built
    out: list[str] = []
    for entry in registries.entries:  # type: ignore[attr-defined]
        if entry.kind is not RegistryKind.NETWORKS or entry.module != module.id:
            continue
        try:
            adapter = registry.network(entry.id)  # type: ignore[attr-defined]
        except ConfigError as exc:
            out.append(coded(
                "no_adapter_is_reachable",
                f"{module.id}: no adapter is reachable for {entry.id} ({exc})",
            ))
            continue
        option_id = getattr(adapter, "option_id", "")
        if option_id != entry.id:
            out.append(coded("adapter_option",
            f"{module.id}: adapter option {option_id} is not {entry.id}"))
        await _signed_intake(module, registries, registry, adapter, entry.id, out)
        # Before the drive, whose strict pass leaves the settings at their bounds.
        first: list[str] = []
        await _first_poll(module, registries, registry, adapter, entry.id, first)
        actions = _action_problems(module, registries, adapter, out)
        await _floor_fact_problems(module, adapter, actions, out)
        await _run_drive(
            reader, calls, module, registries, registry, adapter, entry.id, actions, out,
        )
        _add_first_poll(out, first)
    if calls.unobserved:
        out.append(unobserved_sentence(module.id, calls))
    return out


def webhook_note(network_id: str) -> str:
    """What the last check did not prove about this network's signed webhook, or empty."""
    return _webhook_notes.get(network_id, "")


def _add_first_poll(out: list[str], first: list[str]) -> None:
    """The first poll's own problems. An intake the drive reported is not said twice."""
    failed = any(getattr(item, "code", "") == "intake_did_not_complete" for item in out)
    out.extend(
        item for item in first
        if item not in out
        and not (failed and getattr(item, "code", "") == "intake_did_not_complete")
    )


async def _run_drive(
    reader: object, calls: list[object], module: ModuleInfo, registries: object, registry: object,
    adapter: object, network_id: str, actions: list[tuple[str, str, str]], out: list[str],
) -> None:
    """Drive once at the defaults and once at the strictest bounds. Keep new problems."""

    async def once() -> None:
        await _drive(
            module, registries, registry, adapter, network_id, actions, out,
            strict=getattr(reader, "strict", False), calls=calls,
        )

    before = len(out)
    await _also_strict(reader, once)
    added = out[before:]
    del out[before:]
    for item in added:
        if item not in out:
            out.append(item)


#: For each stored fact a floor may read: a known value it might refuse, and
#: what the core passes when the fact is not stored.
_FACTS = (
    ("person_blocked", lambda now: True, None),
    ("reply_window_open", lambda now: False, None),
    ("answered_at", lambda now: now - timedelta(days=400), None),
    ("answered_kind", lambda now: "harbour.other", ""),
)


async def _floor_fact_problems(
    module: ModuleInfo, adapter: object, actions: list[tuple[str, str, str]], out: list[str],
) -> None:
    """Show the floors what the runtime would, and take one fact away at a time.

    A floor that refuses a fact's bad value has read it, so it must also refuse
    when that fact is not stored. A floor that reads no fact is not judged, and
    a check that raises denies, as it does in the governor.
    """
    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
    from kazsocial.modules.conversations.ports import (
        ConnectedAccountId, InteractionId, NetworkPersonId,
    )
    from kazsocial.modules.governor.ports import JudgedAction

    now = datetime.now(timezone.utc)
    ctx = Context(
        tenant_id=TenantId(new_id()), actor=Actor(ActorKind.SYSTEM, new_id()),
        trace_id="harbour-floors", workspace_id=WorkspaceId(new_id()),
    )
    kinds = sorted(interaction_kinds(module)) or ["conversations.mention"]

    async def allowed(proposed: object) -> set[str] | None:
        """What each floor grants, as two marks: passes, and at most waits for a person."""
        try:
            verdicts = await adapter.check(ctx, proposed)  # type: ignore[attr-defined]
            return (
                {str(item.floor_id) for item in verdicts if item.allowed}
                | {f"{item.floor_id}|open" for item in verdicts
                   if item.allowed or getattr(item, "needs_person", False) is True}
            )
        except Exception:  # noqa: BLE001 - the governor denies what it cannot read
            return None

    ignored: set[tuple[str, str]] = set()
    for action, _method, _role in actions:
        for kind in kinds:
            known = JudgedAction(
                action, ConnectedAccountId(new_id()), text="Hello from the harbour.",
                interaction_id=InteractionId(new_id()), person_id=NetworkPersonId(new_id()),
                answered_kind=kind, answered_at=now, reply_window_open=True,
                person_blocked=False,
            )
            passing = await allowed(known)
            if passing is None:
                continue
            for fact, bad, absent in _FACTS:
                refused = await allowed(replace(known, **{fact: bad(now)}))
                missing = await allowed(replace(known, **{fact: absent}))
                if missing is None:
                    continue
                read = passing if refused is None else passing - refused
                ignored.update((mark.split("|")[0], fact) for mark in read & missing)
    for floor_id, fact in sorted(ignored):
        out.append(coded(
            "floor_ignores_a_missing_fact",
            f"{module.id}: floor {floor_id} reads {fact} and allows when it is not stored",
        ))


def _executable_actions(module: ModuleInfo, registries: object) -> set[str]:
    """Action kinds this module offers to run. Each one needs a binding.

    An action is offered when its option is wired, or points into the module's
    own adapters. A stub that points only at a declaration has no method yet.
    """
    from kazsocial.kernel.options import Status
    from kazsocial.kernel.registry import RegistryKind

    entries = registries.entries  # type: ignore[attr-defined]
    own = {
        entry.id for entry in entries
        if entry.kind is RegistryKind.ACTION_KINDS and entry.module == module.id
    }
    adapters = f"py:{module.package}.adapters"
    later = {
        entry.value.action for entry in entries
        if entry.kind is RegistryKind.OPTIONS
        and entry.value.status is Status.STUB
        and not entry.value.anchor.startswith((adapters + ".", adapters + ":"))
    }
    return own - later


def _action_problems(
    module: ModuleInfo, registries: object, adapter: object, out: list[str],
) -> list[tuple[str, str, str]]:
    """Bindings the dispatcher can call. A bad binding is recorded and left out."""
    import importlib

    from kazsocial.kernel.registry import RegistryKind

    try:
        kinds = importlib.import_module(module.package + ".kinds")
    except ImportError:
        return []
    declared = getattr(kinds, "ACTION_METHODS", ())
    seen: set[str] = set()
    ready: list[tuple[str, str, str]] = []
    for item in declared:
        action, method, role = item[0], item[1], item[2]
        if action in seen:
            out.append(coded("is_bound_twice", f"{module.id}: {action} is bound twice"))
        seen.add(action)
        try:
            registries.get(RegistryKind.ACTION_KINDS, action)  # type: ignore[attr-defined]
        except KeyError:
            out.append(coded(
                "is_not_an_action_kind_2", f"{module.id}: {action} is not an action kind",
            ))
        fn = getattr(adapter, method, None)
        if fn is None:
            out.append(coded("is_not_on_the_adapter", f"{module.id}: {method} is not on the adapter"))
            continue
        params = [p for p in inspect.signature(fn).parameters.values() if p.name != "self"]
        names = tuple(p.name for p in params)
        if not _role_fits(role, names):
            out.append(coded("does_not_match_role", f"{module.id}: {method} does not match role {role}"))
            continue
        ready.append((action, method, role))
    for action in _executable_actions(module, registries):
        if action not in seen:
            out.append(coded("no_binding", f"{module.id}: {action} has no binding"))
    return ready


def _method_is_wired(adapter: object, name: str, registries: object) -> bool:
    """True when this method's option is wired, or the class option is."""
    from kazsocial.kernel.options import Option, Status
    from kazsocial.kernel.registry import RegistryKind
    from kazsocial.options.gates import _method_wired

    options: dict[str, Option] = {}
    for entry in getattr(registries, "entries", ()):
        kind = getattr(entry, "kind", None)
        value = getattr(entry, "value", None)
        if kind is RegistryKind.OPTIONS and isinstance(value, Option):
            options[entry.id] = value
    cls = type(adapter)
    opt = options.get(getattr(cls, "option_id", ""))
    class_wired = opt is not None and opt.status is Status.WIRED
    return _method_wired(cls, name, options, class_wired)


_UUID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
#: The value the check's own vault hands out for any reference.
_MADE_UP = "harbour-made-up-secret"


def _shown(adapter: object, text: str) -> str:
    """One line of *text* fit for a report: no token, query or vault value."""
    from kazsocial.modules.security.ports import redact_secrets, without_query

    config = getattr(adapter, "config", None)
    vault = config.get("secrets") if isinstance(config, dict) else None
    held = getattr(vault, "_held", None)
    text = without_query(redact_secrets(text))
    for secret in (_MADE_UP, *(held.values() if isinstance(held, dict) else ())):
        if secret:
            text = text.replace(secret, "***")
    return " ".join(text.split())[:200]


def _client(module: ModuleInfo, adapter: object) -> tuple[str, str]:
    """Whose client answered, in English and Arabic."""
    config = getattr(adapter, "config", None)
    if isinstance(config, dict) and not isinstance(config.get("http"), _Http):
        return "your for_check client", "عميل for_check الخاص بك"
    declared = hasattr(_fixtures_of(module.package), "HTTP_ANSWER")
    answer = "your fixtures.HTTP_ANSWER" if declared else "status 200 and a default body"
    answer_ar = "بـ fixtures.HTTP_ANSWER" if declared else "بالحالة 200 ومتن افتراضي"
    return (
        f"the check's stand-in client, which answers every request with {answer}",
        f"عميل الفحص البديل، وهو يجيب كل طلب {answer_ar}",
    )


def _requests(adapter: object, made: Sequence[object]) -> str:
    """Method and path of each request. Never a header, a query or a body."""
    found = []
    for item in made[:10]:
        url = getattr(item, "url", None)
        if not isinstance(url, str):
            continue
        method = str(getattr(item, "method", "")).upper()
        path = _UUID.sub("<id>", urlsplit(url).path or "/")
        found.append(f"{_shown(adapter, method)} {_shown(adapter, path)}")
    return ", ".join(found)


def _call_report(
    module: ModuleInfo, adapter: object, made: Sequence[object],
    code: str = "", detail: str = "",
) -> tuple[str, str]:
    """Who answered, what was asked and how it was refused, in both languages."""
    client, client_ar = _client(module, adapter)
    asked = _requests(adapter, made)
    en = f"The call ran against {client}. Requests: {asked or 'none'}."
    ar = f"جرى النداء على {client_ar}. الطلبات: {asked or 'لا شيء'}."
    if code or detail:
        code, detail = _shown(adapter, code), _shown(adapter, detail) or "-"
        en += f" Refusal: code {code or '-'}, detail: {detail}"
        ar += f" الرفض: الرمز {code or '-'}، التفصيل: {detail}"
    return en, ar


def _refusal(exc: BaseException) -> tuple[str, str]:
    """The code and the words of a refusal. Another exception has none to show."""
    from kazsocial.kernel.errors import PolicyRefused, RefusedBeforeEffect

    if isinstance(exc, RefusedBeforeEffect):
        return exc.reason, exc.safe_message
    if isinstance(exc, PolicyRefused):
        return str(getattr(exc, "policy_id", "")), exc.safe_message
    return "", ""


def _wired_failure(
    where: str, module: ModuleInfo, adapter: object, made: Sequence[object], exc: BaseException,
) -> str:
    """One line naming the call, the exception, its place and what was asked."""
    found = wired_failure(where, type(adapter), exc)
    en, ar = _call_report(module, adapter, made, *_refusal(exc))
    return coded("wired_method_raised", f"{found}. {en}", detail=f"{found.fields['detail']}. {ar}")


def _where(module: ModuleInfo, method: object) -> str:
    """The file and the method the check called, so the author can open it."""

    function = getattr(method, "__func__", method)
    name = getattr(function, "__qualname__", "the method")
    try:
        path = Path(inspect.getsourcefile(function) or "")
        shown = path.relative_to(Path(module.path).parent).as_posix()
    except (TypeError, ValueError):
        shown = str(getattr(function, "__module__", ""))
    return f"{shown}, {name}"


def _load_anchor(anchor: str) -> object:
    import importlib

    kind, _, target = anchor.partition(":")
    if kind != "py" or ":" not in target:
        return None
    module_name, _, qualname = target.partition(":")
    try:
        obj = importlib.import_module(module_name)
    except ImportError:
        return None
    for part in qualname.split("."):
        obj = getattr(obj, part, None)
        if obj is None:
            return None
    return obj


async def _drive(
    module: ModuleInfo, registries: object, registry: object, adapter: object,
    network_id: str, actions: list[tuple[str, str, str]], out: list[str],
    strict: bool = False, calls: list[object] | None = None,
) -> None:
    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.effects import EffectResult, Outcome
    from kazsocial.kernel.errors import (
        CredentialsRefused, NotWired, PolicyRefused, RefusedBeforeEffect,
    )
    from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, ConversationId, Interaction,
        InteractionId, NetworkCapabilities, NetworkId, NetworkPersonId, OutgoingContent, Visibility,
        content_digest,
    )
    from kazsocial.modules.flows.services.dispatch import perform_network
    from kazsocial.modules.runtime.services.host import Host
    from kazsocial.testing.permits import _permit_for_check

    calls = [] if calls is None else calls
    now = datetime.now(timezone.utc)
    tenant = TenantId(new_id())
    ctx = Context(
        tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="harbour-trace",
        workspace_id=WorkspaceId(new_id()),
    )
    roles = {role for _action, _method, role in actions}
    account_external, person, thread = _sent_ids(module.package, roles)
    account = ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,  # type: ignore[arg-type]
        network=NetworkId(network_id), external_id=account_external, handle="harbour",
        status=AccountStatus.CONNECTED, connected_at=now,
    )
    _send_from(adapter, account)
    try:
        caps = await adapter.capabilities(ctx, account.id)  # type: ignore[attr-defined]
    except Exception:
        caps = None
    if isinstance(caps, NetworkCapabilities) and str(caps.network) != network_id:
        out.append(coded("capabilities_names",
            f"{module.id}: capabilities names {caps.network}, not {network_id}"))
    names = {method for _action, method, _role in actions}
    guard = _Guard(adapter, module.id, out, names)
    guarded = _Registry(registry, {network_id: guard})
    conversations = _Conversations(account, registries, person=person, thread=thread)
    host = Host(guarded, conversations, _Flows())
    mode = guarded.intake(network_id)
    fetch = getattr(adapter, "fetch_new", None)
    if mode != "webhook" and (fetch is None or not _binds(fetch, (ctx, account.id, None))):
        out.append(coded("intake_call",
            f"{module.id}: fetch_new does not accept the intake call"))
    entry = "receive" if mode == "webhook" else "fetch_new"
    takes = _method_is_wired(adapter, entry, registries)
    for variant in (0, 1):
        conversations.variant = variant
        asked = len(calls)
        conversations.refused = ""
        try:
            if mode == "stream":
                pass  # The host refuses to poll a stream: there is nothing to drive.
            elif mode == "webhook":
                await host.webhook(
                    ctx, account.id, {"x-signature": f"v1={variant}"}, _TEXTS[variant].encode(),
                )
            else:
                await host.poll(ctx, account.id)
        except Exception as exc:
            # A wired intake has to finish: NotWired from it fails too. At the
            # strictest setting, keeping it may mean refusing to fetch. The
            # actions are still driven.
            if takes and not (
                strict and isinstance(exc, RefusedBeforeEffect)
                and not isinstance(exc, CredentialsRefused)
            ):
                en, ar = _call_report(module, adapter, calls[asked:], *_refusal(exc))
                out.append(coded(
                    "intake_did_not_complete",
                    f"{module.id}: the intake did not complete: {entry} "
                    f"or what it returned raised {raised_at(type(adapter), exc)[0]}. {en}",
                    detail=ar,
                ))
        else:
            if takes and conversations.refused:
                out.append(_refused_intake(module, entry, conversations.refused))
        interaction = Interaction(
            id=InteractionId(new_id()), account_id=account.id, network=NetworkId(network_id),
            kind="note", external_id=f"post-{variant}", visibility=Visibility.PUBLIC,
            occurred_at=now, received_at=now, person_id=NetworkPersonId(new_id()),
            conversation_id=ConversationId(new_id()),
        )
        content = OutgoingContent(text=_TEXTS[variant], language="en", extras={"effect_id": new_id()})
        # A swapped role must not be able to hide behind one shared string.
        fixtures = {
            "account": account.external_id,
            "post": interaction.external_id,
            "person": person,
            "conversation": thread,
            "content": content.text,
        }
        if len(set(fixtures.values())) != len(fixtures):
            out.append(coded("role_fixtures", f"{module.id}: the role fixtures are not distinct"))
        for action, method, role in actions:
            wired = _method_is_wired(adapter, method, registries)
            covered, raised = None, None
            before = len(calls)
            fn = getattr(adapter, method, None)
            arguments = tuple(object() for _ in _ROLE_NAMES.get(role, ()))
            if fn is None or not arguments or not _binds(fn, arguments):
                out.append(coded("does_not_match_role", f"{module.id}: {method} does not match role {role}"))
                continue

            async def deliver(
                said: object, *, action: str = action, method: str = method, role: str = role,
            ) -> object:
                """One call through the runtime's own dispatcher, with a permit of its own."""
                permit = _permit_for_check(
                    tenant, action, network_id, str(account.id), str(interaction.id),
                    content_digest(content.text),
                )
                return await perform_network(
                    guard, method, role, ctx, permit, interaction, interaction.person_id,
                    said, conversations, still_allowed=_allowed,
                )

            def failed(
                exc: BaseException, *, action: str = action, method: str = method,
                before: int = before,
            ) -> str:
                """This call's problem, with the requests it made."""
                return _wired_failure(
                    f"{module.id}: {action} {method}", module, adapter, calls[before:], exc,
                )

            try:
                covered = await deliver(content)
            except NotWired as exc:
                if wired:
                    out.append(failed(exc))
            except RefusedBeforeEffect as exc:
                raised = exc
                # At the strictest setting, keeping it may mean refusing the sample text.
                if wired and not strict:
                    out.append(failed(exc))
            except PolicyRefused as exc:
                if getattr(exc, "policy_id", "") == "runtime.dispatch":
                    out.append(coded("is_not_on_the_adapter", f"{module.id}: {method} is not on the adapter"))
                elif wired:
                    out.append(failed(exc))
            except TypeError as exc:
                if wired:
                    out.append(failed(exc))
            except Exception as exc:
                if wired:
                    out.append(failed(exc))
            kept = _kept_by_refusing(
                module, method, covered, raised, calls[before:], strict, out)
            if (
                isinstance(covered, EffectResult) and covered.outcome is not Outcome.DONE
                and not kept
            ):
                en, ar = _call_report(
                    module, adapter, calls[before:], covered.outcome.value, covered.detail,
                )
                client, _ = _client(module, adapter)
                out.append(coded(
                    "does_not_complete_against_its_own_simulator",
                    f"{module.id}: {method} does not complete against {client.split(',')[0]} "
                    f"({covered.outcome.value}): {_where(module, fn)}. {en}",
                    detail=ar,
                ))
            needs = getattr(type(adapter), "runtime_needs", None) or {}
            if method == "send_private" and wired and "template_name" in needs.get("store", ()):
                await _template_sends(
                    module, adapter, method, deliver, content, calls, strict, out,
                )
            bad_permits = (
                (
                    "wrong action",
                    _permit_for_check(
                        tenant,
                        "conversations.publish" if action != "conversations.publish"
                        else "conversations.reply",
                        network_id, str(account.id), str(interaction.id),
                        content_digest(content.text),
                    ),
                ),
                (
                    "wrong network",
                    _permit_for_check(
                        tenant, action, network_id + ".other", str(account.id),
                        str(interaction.id), content_digest(content.text),
                    ),
                ),
                (
                    "wrong account",
                    _permit_for_check(
                        tenant, action, network_id, str(new_id()),
                        str(interaction.id), content_digest(content.text),
                    ),
                ),
                (
                    "wrong tenant",
                    _permit_for_check(
                        TenantId(new_id()), action, network_id, str(account.id),
                        str(interaction.id), content_digest(content.text),
                    ),
                ),
                (
                    "expired",
                    _permit_for_check(
                        tenant, action, network_id, str(account.id),
                        str(interaction.id), content_digest(content.text), expired=True,
                    ),
                ),
            )
            for reason, bad_permit in bad_permits:
                guard.refusing = reason
                sent = len(calls)
                try:
                    await perform_network(
                        guard, method, role, ctx, bad_permit,
                        interaction, interaction.person_id, content, conversations,
                        still_allowed=_allowed,
                    )
                except Exception:
                    pass
                finally:
                    guard.refusing = ""
                if len(calls) > sent:
                    out.append(coded(
                        "sent_before_refusing_a_permit",
                        f"{module.id}: {method} called the platform with a permit that does not "
                        f"cover the call ({reason})",
                    ))


async def _allowed() -> bool:
    """The check's own answer to "still allowed?": it has nothing to revoke."""
    return True


def _sends(made: Sequence[object]) -> bool:
    """Whether any request made could deliver, by the guard's own rule."""
    return any(
        writes(str(getattr(item, "method", "")), bool(getattr(item, "delivers_nothing", False)))
        for item in made
    )


def _said_no(result: object, raised: BaseException | None) -> bool:
    """Whether the adapter refused, raised or returned."""
    from kazsocial.kernel.effects import EffectResult, Outcome
    from kazsocial.kernel.errors import RefusedBeforeEffect

    return isinstance(raised, RefusedBeforeEffect) or (
        isinstance(result, EffectResult) and result.outcome is Outcome.REFUSED
    )


def _kept_by_refusing(
    module: ModuleInfo, method: str, result: object, raised: BaseException | None,
    made: Sequence[object], strict: bool, out: list[str],
) -> bool:
    """Whether a refusal keeps the limit, for a send that may be refused for it.

    At the strictest setting it does, however it is said, and only while nothing
    was written to the platform: a write before it is reported.
    """
    kept = strict and _said_no(result, raised)
    if kept and _sends(made):
        out.append(coded(
            "sent_before_refusing",
            f"{module.id}: {method} called the platform and then refused",
        ))
    return kept


def _refused_intake(module: ModuleInfo, entry: str, raised: str) -> str:
    """The host returns normally after a refused sign-in: the check says it."""
    return coded(
        "intake_did_not_complete",
        f"{module.id}: the intake did not complete: {entry} raised {raised} against the "
        "check's stand-ins, which refuse no sign-in",
    )


class _Conversations:
    def __init__(
        self, account: object, registries: object, *,
        person: str = _PERSON, thread: str = _THREAD,
    ) -> None:
        from kazsocial.kernel.ids import new_id

        self._account = account
        self._person = person
        self._thread = thread
        self._cursor_id = new_id()
        self.variant = 0
        #: What a refused sign-in was, when the host reported one.
        self.refused = ""
        self.registries = registries
        self.config = {"database": _Database()}

    async def get_account(self, ctx: object, account_id: object) -> object:
        del ctx, account_id
        return self._account

    async def intake_cursor(self, ctx: object, account_id: object, stream: str) -> object:
        del ctx, account_id, stream

        class _Previous:
            pass

        found = _Previous()
        found.id = self._cursor_id  # type: ignore[attr-defined]
        found.cursor = _CURSORS[self.variant]  # type: ignore[attr-defined]
        return found

    async def observe_person(self, ctx: object, person: object) -> object:
        del ctx
        return person.id  # type: ignore[attr-defined]

    async def upsert_conversation(self, ctx: object, conversation: object) -> object:
        del ctx
        return conversation.id  # type: ignore[attr-defined]

    async def advance_intake(
        self, ctx: object, cursor: object, interactions: object, *, people: object = (),
        conversations: object = (), events: object = (), reply_tokens: object = (),
        edit_ids: object = None,
    ) -> object:
        """The port's own signature and result. Nothing is stored."""
        from kazsocial.modules.conversations.ports import IntakeBatch

        del ctx, people, conversations, events, reply_tokens, edit_ids
        return IntakeBatch(cursor, tuple(item.id for item in interactions))  # type: ignore

    async def apply_events(self, ctx: object, account_id: object, events: object) -> None:
        del ctx, account_id, events

    async def honour_reports(self, ctx: object, account_id: object, reports: object) -> int:
        """What a report withdraws. Nothing is stored here, so nothing is taken back."""
        del ctx, account_id, reports
        return 0

    async def require_sign_in(
        self, ctx: object, account_id: object, connected_at: object, *, withdrawn: bool = False,
    ) -> bool:
        """Nothing is stored. The refusal is kept: the host returns normally after it."""
        del ctx, account_id, connected_at
        self.refused = "ConsentWithdrawn" if withdrawn else "CredentialsRefused"
        return False

    async def claim_intake_work(
        self, ctx: object, account_id: object, skip: object, *, lease_s: object = 60.0,
    ) -> None:
        del ctx, account_id, skip, lease_s
        return None

    async def get_person(self, ctx: object, person_id: object) -> object:
        found = await _stand_in_person(ctx, person_id, str(self._account.network))
        if self._person == _PERSON:
            return found
        return replace(found, external_user_id=self._person)

    async def stop_pending(self, ctx: object, person_id: object) -> bool:
        del ctx, person_id
        return False

    async def get_conversation(self, ctx: object, conversation_id: object) -> object:
        from kazsocial.modules.conversations.ports import Conversation, Visibility

        del ctx
        now = datetime.now(timezone.utc)
        return Conversation(
            id=conversation_id, account_id=self._account.id,  # type: ignore[arg-type]
            network=self._account.network, external_id=self._thread,  # type: ignore
            visibility=Visibility.PRIVATE, started_at=now, last_activity_at=now,
        )


class _Polled(_Conversations):
    """A store that starts with no cursor and keeps exactly the one it is given."""

    def __init__(self, account: object, registries: object) -> None:
        super().__init__(account, registries)
        self.cursor: object = None
        self.stored: set[str] = set()

    async def intake_cursor(self, ctx: object, account_id: object, stream: str) -> object:
        del ctx, account_id, stream
        return self.cursor

    async def advance_intake(
        self, ctx: object, cursor: object, interactions: object, **rest: object,
    ) -> object:
        self.cursor = cursor
        self.stored.update(item.external_id for item in interactions)  # type: ignore
        return await super().advance_intake(ctx, cursor, interactions, **rest)


def repeated_arrival_note(network_id: str) -> str:
    """Said when both arrivals had one id, so the second could not be told from the first."""
    return _repeat_notes.get(network_id, "")


def first_poll_note(network_id: str) -> str:
    """What the last check did not prove about this network's polling, or empty."""
    return _first_poll_notes.get(network_id, "")


async def _first_poll(
    module: ModuleInfo, registries: object, registry: object, adapter: object,
    network_id: str, out: list[str],
) -> None:
    """A first poll with no cursor, then messages that arrive, read with what it kept.

    ``for_check`` supplies ``message_arrives``: given the account's id on the
    platform, it makes one new message arrive at the module's simulator and
    returns that message's ``external_id``. One arrives after the first poll,
    and one after a poll that found nothing.
    """
    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId,
    )
    from kazsocial.modules.runtime.services.host import Host

    _first_poll_notes.pop(network_id, None)
    _repeat_notes.pop(network_id, None)
    if (
        registry.intake(network_id) != "polling"  # type: ignore[attr-defined]
        or not _method_is_wired(adapter, "fetch_new", registries)
    ):
        return
    workspace = WorkspaceId(new_id())
    ctx = Context(
        tenant_id=TenantId(new_id()), actor=Actor(ActorKind.SYSTEM, new_id()),
        trace_id="harbour-trace", workspace_id=workspace,
    )
    account = ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=workspace,
        network=NetworkId(network_id), external_id="harbour-account", handle="harbour",
        status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
    )
    arrives = getattr(adapter, "config", {}).get("message_arrives")
    store = _Polled(account, registries)
    host = Host(
        _Registry(registry, {network_id: _Guard(adapter, module.id, out, set())}),
        store, _Flows(),
    )
    try:
        await host.poll(ctx, account.id)
        if store.refused:
            out.append(_refused_intake(module, "fetch_new", store.refused))
            return
        if not callable(arrives):
            _first_poll_notes[network_id] = (
                f"It was not proved that {network_id} receives a message that arrives after "
                "its first poll: for_check supplies no message_arrives. "
                f"لم يثبت أن {network_id} يستقبل رسالة تصل بعد استطلاعه الأول: "
                "لا يقدم for_check المفتاح message_arrives."
            )
            return
        arrived: list[object] = []
        for after_an_empty_poll in (False, True):
            if after_an_empty_poll:
                await host.poll(ctx, account.id)
            # Only what this poll stores counts: a simulator may reuse an id.
            store.stored.clear()
            sent = arrives(account.external_id)
            if inspect.isawaitable(sent):
                sent = await sent
            if sent in arrived:
                _repeat_notes[network_id] = (
                    f"It was not proved that {network_id} receives its second arrival: "
                    f"message_arrives returned {sent} twice, so the first message read "
                    "again would look like the second. "
                    f"لم يثبت أن {network_id} يستقبل الرسالة الثانية: أعاد message_arrives "
                    f"المعرف {sent} مرتين، فقراءة الأولى من جديد تبدو كالثانية."
                )
            arrived.append(sent)
            await host.poll(ctx, account.id)
            if store.refused:
                out.append(_refused_intake(module, "fetch_new", store.refused))
                return
            if sent not in store.stored:
                when = "after a poll that found nothing" if after_an_empty_poll \
                    else "after the first poll"
                out.append(coded(
                    "first_poll_lost_a_message",
                    f"{module.id}: a message that arrived {when} did not come with the cursor "
                    "fetch_new had returned",
                ))
                return
    except Exception as exc:
        out.append(coded(
            "intake_did_not_complete",
            f"{module.id}: the intake did not complete: the first poll, with no cursor, or one "
            f"after it raised {raised_at(type(adapter), exc)[0]}",
        ))


class _Flows:
    async def run(self, ctx: object, interaction_id: object) -> None:
        del ctx, interaction_id


class _Hooked(_Conversations):
    """Two accounts on one webhook address, and what intake stored for them."""

    def __init__(self, accounts: tuple, registries: object) -> None:
        super().__init__(accounts[0], registries)
        self.accounts = accounts
        #: (account id, external id) of each message and event that arrived.
        self.stored: set[tuple[object, str]] = set()

    async def get_account(self, ctx: object, account_id: object) -> object:
        del ctx
        return next(item for item in self.accounts if item.id == account_id)

    async def accounts_at_webhook(self, ctx: object, digest: bytes) -> tuple:
        del ctx, digest
        return self.accounts

    async def advance_intake(
        self, ctx: object, cursor: object, interactions: object, *, people: object = (),
        conversations: object = (), events: object = (), reply_tokens: object = (),
        edit_ids: object = None,
    ) -> object:
        self.stored.update((item.account_id, item.external_id) for item in interactions)  # type: ignore
        self.stored.update((cursor.account_id, item.external_id) for item in events)  # type: ignore
        return await super().advance_intake(ctx, cursor, interactions)

    async def apply_events(self, ctx: object, account_id: object, events: object) -> None:
        del ctx
        self.stored.update((account_id, item.external_id) for item in events)  # type: ignore


class _Vault:
    """Each account's own secret, by its reference."""

    def __init__(self, held: dict) -> None:
        self._held = held

    async def resolve(self, ctx: object, ref: object) -> object:
        from kazsocial.modules.security.ports import SecretValue

        del ctx
        return SecretValue(self._held[ref.id])  # type: ignore[attr-defined]

    async def resolve_accepted(self, ctx: object, ref: object) -> tuple[object, ...]:
        return (await self.resolve(ctx, ref),)

    async def seal_value(self, ctx: object, value: object, *, aad: bytes) -> bytes:
        """A delivery that carries a reply token has it sealed before it is stored."""
        del ctx, value, aad
        return b"sealed"


async def _signed_intake(
    module: ModuleInfo, registries: object, registry: object, adapter: object,
    network_id: str, out: list[str],
) -> None:
    """The module's signed webhook through the runtime's own front door.

    ``fixtures.SIGNED_WEBHOOK`` names the account and the item the body carries.
    Two accounts share the address, and one of them holds the fixture's secret.
    The named item has to reach storage, and nothing may be stored under the
    account whose secret did not sign. Which account an item names is the
    core's to keep. An item that names none is tried at an address with that one
    account, and whose it is is said to be unproved.
    """
    from uuid import uuid4

    from kazsocial.kernel.context import Context
    from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId,
    )
    from kazsocial.modules.runtime.services.host import Host
    from kazsocial.modules.security.ports import keys_as

    _webhook_notes.pop(network_id, None)
    fixture = _signed_fixture(type(adapter))
    config = getattr(adapter, "config", None)
    if (
        fixture is None
        or registry.intake(network_id) != "webhook"  # type: ignore[attr-defined]
        or not _method_is_wired(adapter, "verify_webhook", registries)
    ):
        return  # a missing fixture is the signature check's own problem
    if not isinstance(config, dict):
        _webhook_notes[network_id] = (
            f"It was not proved that {network_id} stores and answers its signed webhook: "
            "the adapter's config is not a dict, so the check cannot give it each account's "
            f"secret. لم يثبت أن {network_id} يخزّن الويب هوك الموقّع ويجيب عنه: إعداد "
            "المحول ليس dict، فلا يستطيع الفحص إعطاءه سر كل حساب."
        )
        return
    said, expected = fixture.get("external_account_id"), fixture.get("external_id")
    if not (isinstance(said, str) and said and isinstance(expected, str) and expected):
        out.append(coded(
            "signed_event_not_stored",
            f"{module.id}: fixtures.SIGNED_WEBHOOK needs external_account_id and external_id, "
            "the account and the item its body names",
        ))
        return
    secret = str(fixture["secret"])
    other = _other_secret(fixture, secret)
    tenant = TenantId(new_id())
    workspace = WorkspaceId(new_id())
    now = datetime.now(timezone.utc)

    def account(external_id: str, ref: object) -> object:
        return ConnectedAccount(
            id=ConnectedAccountId(new_id()), workspace_id=workspace,
            network=NetworkId(network_id), external_id=external_id, handle="harbour",
            status=AccountStatus.CONNECTED, connected_at=now, webhook_secret_ref=ref,
        )

    class _Routes:
        async def resolve_state(self, kind: object, key: str) -> tuple[object, bool]:
            del kind, key
            return tenant, True

    #: What receive returned, in either delivery.
    parsed: list = []

    async def deliver(named: str, second: str, alone: bool = False) -> tuple[set, tuple, object]:
        refs = (uuid4(), uuid4())
        accounts = (account(said, refs[0]), account(said + "-other", refs[1]))
        conversations = _Hooked(accounts[:1] if alone else accounts, registries)
        saved = dict(config)
        try:
            config["secrets"] = _Vault({refs[0]: named, refs[1]: second})
            config["secret"] = "made-up-setting-no-account-has"
            when = fixture.get("timestamp")
            if isinstance(when, str) and when.isdigit():
                config["now"] = int(when)
            host = Host(
                _Registry(registry, {network_id: _Watched(adapter, parsed)}),
                conversations, _Flows(), routes=_Routes(),
                webhook_url=str(fixture.get("url") or "") or None,
            )
            # A signed token's key set comes from the fixture: the check asks nobody.
            with keys_as(str(fixture.get("keys") or "")):
                reply = await host.receive_webhook(
                    "harbour-key", "POST", {}, dict(fixture["headers"]), bytes(fixture["body"]),
                )
        finally:
            config.clear()
            config.update(saved)
        return conversations.stored, (accounts[0].id, accounts[1].id), reply

    stored, (mine, theirs), reply = await deliver(secret, other)
    # The core stores an item that names no account only at an address with one.
    alone = (mine, expected) not in stored and any(
        getattr(item, "external_id", "") == expected
        and not getattr(item, "external_account_id", "") for item in parsed)
    if alone:
        shared = {item for account_id, item in stored if account_id == theirs}
        stored, (mine, theirs), reply = await deliver(secret, other, True)
        stored = stored | {(theirs, item) for item in shared}
    if (mine, expected) not in stored:
        out.append(coded(
            "signed_event_not_stored",
            f"{module.id}: the signed webhook was answered {reply.status} and {expected} "
            f"was not stored for account {said}. The item's network, "
            "external_account_id, kind and visibility must be ones intake accepts",
        ))
        return
    if not 200 <= reply.status < 300:
        out.append(coded(
            "intake_did_not_complete",
            f"{module.id}: the intake did not complete: the signed webhook was stored and then "
            f"answered {reply.status}, so the platform would deliver it again",
        ))
    wrong = {item for account_id, item in stored if account_id == theirs}
    stored, (mine, _theirs), _reply = await deliver(other, secret)
    wrong |= {item for account_id, item in stored if account_id == mine}
    if alone:
        stored, _accounts, _reply = await deliver(other, secret, True)
        wrong |= {item for _account_id, item in stored}
    if wrong:
        out.append(coded(
            "another_accounts_secret_was_accepted",
            f"{module.id}: {', '.join(sorted(wrong))} was stored for an account whose secret "
            "did not sign it",
        ))
    _note_unnamed(adapter, network_id, parsed)


def _note_unnamed(adapter: object, network_id: str, parsed: list) -> None:
    """Say that whose an unnamed item is was not proved. Only a taking-away goes wider."""
    from kazsocial.modules.conversations.ports import EVERY_ACCOUNT

    effects = getattr(adapter, "EVENT_EFFECTS", {})
    unnamed = sorted({
        str(getattr(item, "external_id", "")) for item in parsed
        if not getattr(item, "external_account_id", "")
        and effects.get(getattr(item, "kind", None)) not in EVERY_ACCOUNT
    })
    if not unnamed:
        return
    ids = ", ".join(unnamed)
    _webhook_notes[network_id] = (
        f"It was not proved whose {ids} is: receive of {network_id} gives it no "
        "external_account_id. The core stores it only at an address with one account. "
        f"لم يثبت لمن {ids}: لا يعطيه receive في {network_id} قيمة external_account_id. "
        "ولا تخزّنه النواة إلا على عنوان فيه حساب واحد."
    )


async def _template_sends(
    module: ModuleInfo, adapter: object, method: str, deliver: object, content: object,
    calls: list[object], strict: bool, out: list[str],
) -> None:
    """Send an approved template, then one the store no longer has as approved.

    The first has to finish. For the second the adapter is told None, and it has
    to refuse before anything is sent.
    """
    from uuid import uuid4

    from kazsocial.kernel.effects import EffectResult, Outcome

    for template_id, approved in ((uuid4(), True), (UNAVAILABLE_TEMPLATE, False)):
        sent = len(calls)
        result, failed = None, None
        try:
            result = await deliver(replace(content, template_id=template_id))  # type: ignore
        except Exception as exc:  # noqa: BLE001 - a refusal or a fault, told apart below
            failed = exc
        done = isinstance(result, EffectResult) and result.outcome is Outcome.DONE
        if (
            approved and not done
            and not _kept_by_refusing(module, method, result, failed, calls[sent:], strict, out)
        ):
            if isinstance(result, EffectResult):
                said = (result.outcome.value, result.detail)
            else:
                said = _refusal(failed) if failed else ("", "")
            en, ar = _call_report(module, adapter, calls[sent:], *said)
            out.append(coded(
                "does_not_complete_against_its_own_simulator",
                f"{module.id}: {method} does not send an approved template. {en}",
                detail=ar,
            ))
        # A fault of another kind is no refusal, though nothing was sent.
        if not approved and (done or _sends(calls[sent:]) or not _said_no(result, failed)):
            did = "sent" if done or _sends(calls[sent:]) else "did not refuse"
            out.append(coded(
                "sent_an_unavailable_template",
                f"{module.id}: {method} {did} a template that template_name no longer returns",
            ))

