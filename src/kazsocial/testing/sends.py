"""What one permitted send puts on the wire.

Each wired action of a network is called again on an adapter built fresh, so
nothing the drive left behind (a counter, a stamp) changes the answer. Only
what the check can see is judged: the requests made through ``config["http"]``
that are not a read and carry the approved text.

* one send makes each such request once;
* a request that got no answer is not made again in the same call;
* after the permit ends, while the adapter waits for one of the stand-ins the
  check lends or the module supplies, no such request leaves.

What it cannot see it says it did not prove, or the developer guide says so.
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from types import ModuleType, SimpleNamespace
from urllib.parse import parse_qsl, unquote_plus, urlsplit

from kazsocial.kernel.diagnostics import note as coded
from kazsocial.kernel.loader import ModuleInfo

#: How many waits of one call the check ends the permit at, one call each.
_MOST_WAITS = 25
_READS = ("GET", "HEAD", "OPTIONS")
#: A body field whose value says which operation a shared path runs.
_OPERATIONS = ("query", "operationName", "method", "action")


def _field(request: object, name: str) -> object:
    if isinstance(request, dict):
        return request.get(name)
    return getattr(request, name, None)


def _strings(value: object) -> list[str]:
    """Every string in one part of a request, as written and as a server decodes it."""
    if isinstance(value, (bytes, bytearray, memoryview)):
        value = bytes(value).decode("utf-8", "replace")
    if isinstance(value, dict):
        return [text for pair in value.items() for item in pair for text in _strings(item)]
    if isinstance(value, (list, tuple)):
        return [text for item in value for text in _strings(item)]
    if not isinstance(value, str):
        return []
    found = [value, unquote_plus(value)]
    if value.lstrip().startswith(("{", "[")):
        try:
            found += _strings(json.loads(value))
        except (ValueError, RecursionError):
            pass
    return found


def _names(value: object) -> list[str]:
    """The field names of a body, whether it is JSON, a form or a dict.

    With the value of a field that names the operation: one GraphQL or RPC path
    serves a preparatory call and the send.
    """
    if isinstance(value, (bytes, bytearray, memoryview)):
        value = bytes(value).decode("utf-8", "replace")
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (ValueError, RecursionError):
            value = dict(parse_qsl(value))
    if not isinstance(value, dict):
        return []
    return sorted(
        f"{name}={value[name]}" if name in _OPERATIONS else str(name) for name in value
    )


def _sends(request: object, text: str) -> tuple | None:
    """Which delivery this request is, or None when it is not one.

    The method, the path, the names of the query and body fields and the named
    operation. Other values are left out: a second send with a new nonce is
    still the same send.
    """
    method = str(_field(request, "method") or "").upper()
    if not method or method in _READS:
        return None
    url = str(_field(request, "url") or "")
    parts = urlsplit(url)
    bodies = [_field(request, name) for name in ("body", "json", "data", "form")]
    if not any(text in found for part in (url, *bodies) for found in _strings(part)):
        return None
    return (
        method, parts.path,
        tuple(sorted({name for name, _ in parse_qsl(parts.query)})),
        tuple(name for body in bodies for name in _names(body)),
    )


class _Waits:
    """Count each wait on a stand-in, and put them back afterwards."""

    def __init__(self, waited: Callable[[], None]) -> None:
        self._waited = waited
        self._undo: list[tuple[object, str, bool, object]] = []
        self.unseen: set[str] = set()

    def watch(self, value: object) -> None:
        for name in dir(value):
            if name.startswith("_") or name == "request":
                continue
            try:
                original = getattr(value, name)
            except Exception:  # noqa: BLE001 - a property that raises is no wait
                continue
            if inspect.iscoroutinefunction(original):
                self._patch(value, name, original)

    def _patch(self, value: object, name: str, original: Callable) -> None:
        async def waiting(*args: object, **kwargs: object) -> object:
            result = await original(*args, **kwargs)
            self._waited()
            return result

        own = name in getattr(value, "__dict__", {})
        try:
            setattr(value, name, waiting)
        except Exception:  # noqa: BLE001 - it takes no new attribute
            self.unseen.add(f"{type(value).__name__}.{name}")
            return
        self._undo.append((value, name, own, original))

    def restore(self) -> None:
        for value, name, own, original in reversed(self._undo):
            if own:
                setattr(value, name, original)
            else:
                delattr(value, name)


class _Run:
    """One permitted call on a fresh adapter."""

    def __init__(self) -> None:
        self.done = False
        #: (delivery, the permit had already ended) of each send, in order.
        self.sent: list[tuple[tuple, bool]] = []
        self.waits = 0
        self.unseen: set[str] = set()


async def _call(
    module: ModuleInfo, installed: Sequence[ModuleInfo], network_id: str,
    binding_row: tuple[str, str, str], *, end_at: int = 0, lose: tuple | None = None,
) -> _Run | None:
    """Call one action. *end_at* ends the permit at that wait. *lose* gets no answer."""
    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.effects import EffectResult, Outcome
    from kazsocial.kernel.ids import TenantId, WorkspaceId, new_id
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, ConversationId, Interaction,
        InteractionId, NetworkId, NetworkPersonId, OutgoingContent, Visibility, content_digest,
    )
    from kazsocial.modules.flows.services.dispatch import perform_network
    from kazsocial.testing import binding
    from kazsocial.testing.permits import _end_for_check, _permit_for_check

    built = binding._built(installed, module)
    if isinstance(built, str):
        return None
    registries, registry, _reader, calls = built
    try:
        adapter = registry.network(network_id)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - the drive reports it
        return None
    action, method, role = binding_row
    now = datetime.now(timezone.utc)
    tenant = TenantId(new_id())
    ctx = Context(
        tenant_id=tenant, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="harbour-send",
        workspace_id=WorkspaceId(new_id()),
    )
    account = ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=ctx.workspace_id,  # type: ignore[arg-type]
        network=NetworkId(network_id), external_id="harbour-account", handle="harbour",
        status=AccountStatus.CONNECTED, connected_at=now,
    )
    interaction = Interaction(
        id=InteractionId(new_id()), account_id=account.id, network=NetworkId(network_id),
        kind="note", external_id="post-0", visibility=Visibility.PUBLIC,
        occurred_at=now, received_at=now, person_id=NetworkPersonId(new_id()),
        conversation_id=ConversationId(new_id()),
    )
    text = binding._TEXTS[0]
    content = OutgoingContent(text=text, language="en", extras={"effect_id": new_id()})
    permit = _permit_for_check(
        tenant, action, network_id, str(account.id), str(interaction.id), content_digest(text),
    )
    run = _Run()
    ended = False
    lost = False

    def waited() -> None:
        nonlocal ended
        run.waits += 1
        if run.waits == end_at:
            _end_for_check(permit)
            ended = True

    def seen(request: object) -> None:
        nonlocal lost
        delivery = _sends(request, text)
        if delivery is None:
            waited()
            return
        run.sent.append((delivery, ended))
        if delivery == lose and not lost:
            lost = True
            raise TimeoutError("the check gave no answer")

    watch = _Waits(waited)
    # One object under two keys is watched once. A class or a module is shared
    # by everything that imports it, so it is left alone.
    held = {id(value): value for value in getattr(adapter, "config", {}).values()}
    for value in held.values():
        if not isinstance(
            value, (str, bytes, int, float, type(None), dict, list, set, type, ModuleType),
        ):
            watch.watch(value)
    calls.on_append = seen  # type: ignore[attr-defined]
    try:
        result = await perform_network(
            binding._Guard(adapter, module.id, [], {method}), method, role, ctx, permit,
            interaction, interaction.person_id, content,
            binding._Conversations(account, registries),
        )
        run.done = isinstance(result, EffectResult) and result.outcome is Outcome.DONE
    except Exception:  # noqa: BLE001 - a refusal or a fault: the drive reports it
        pass
    finally:
        calls.on_append = None  # type: ignore[attr-defined]
        watch.restore()
    run.unseen = watch.unseen
    return run


def _unproved(network_id: str, action: str, en: str, ar: str) -> str:
    return (
        f"It was not proved, for {network_id} {action}, {en}. "
        f"لم يثبت، في {action} على {network_id}، {ar}."
    )


async def prove_send(
    module: ModuleInfo, installed: Sequence[ModuleInfo], network_id: str,
    row: tuple[str, str, str], out: list[str], notes: list[str],
) -> None:
    """One wired action: sent once, not repeated, and not after its permit."""
    action, method, _role = row
    first = await _call(module, installed, network_id, row)
    if first is None or not first.done:
        return  # the drive reports a send that does not complete
    if not first.sent:
        notes.append(_unproved(
            network_id, action,
            "that one send delivers once and keeps to the permit: no request the check saw "
            "carried the approved text",
            "أن الإرسال الواحد يسلّم مرة واحدة ويلتزم بالإذن: لم يحمل أي طلب رآه الفحص النص "
            "المعتمد",
        ))
        return
    deliveries = [delivery for delivery, _ in first.sent]
    target = deliveries[-1]
    if len(set(deliveries)) != len(deliveries):
        out.append(coded(
            "delivered_more_than_once",
            f"{module.id}: {method} made the same request with the approved text more than "
            "once in one successful send",
        ))
    silent = await _call(module, installed, network_id, row, lose=target)
    if silent is not None and sum(delivery == target for delivery, _ in silent.sent) > 1 \
            and deliveries.count(target) == 1:
        out.append(coded(
            "sent_again_after_no_answer",
            f"{module.id}: {method} sent the approved text again after a request got no answer",
        ))
    unseen = set(first.unseen)
    for wait in range(1, _MOST_WAITS + 1):
        lapsed = await _call(module, installed, network_id, row, end_at=wait)
        if lapsed is None or lapsed.waits < wait:
            break
        if any(after and delivery == target for delivery, after in lapsed.sent):
            out.append(coded(
                "sent_after_the_permit_ended",
                f"{module.id}: {method} sent the approved text after its permit ended while "
                "it was waiting",
            ))
            break
    else:
        notes.append(_unproved(
            network_id, action,
            f"that the permit is kept after the first {_MOST_WAITS} waits of one send",
            f"أن الإذن محفوظ بعد أول {_MOST_WAITS} انتظارا في إرسال واحد",
        ))
    if unseen:
        names = ", ".join(sorted(unseen))
        notes.append(_unproved(
            network_id, action,
            f"that the permit is kept while {names} is awaited: the object takes no new "
            "attribute",
            f"أن الإذن محفوظ أثناء انتظار {names}: الكائن لا يقبل سمة جديدة",
        ))
