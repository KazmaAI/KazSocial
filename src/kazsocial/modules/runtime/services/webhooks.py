"""The way in for a network's webhook: one address, one call, any web framework.

An address is a secret path. Its key is made once and only its digest is kept,
on the accounts it serves and in the tenant routes, which name the organisation
before anything else is known. One address serves one organisation and one
platform, with any number of that organisation's accounts of it: a platform may
put several of them in one body. Each item goes to the account it names, and
only when that account's own secret signed the body.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import itertools
import logging
import secrets
from collections.abc import Mapping
from dataclasses import dataclass, replace

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.webhooks import BodyChallenge, DeliveryAnswer, address_of
from kazsocial.modules.conversations.ports import (
    AccountStatus, EventEffect, answering_with, is_opt_out_request, verifying_with,
    without_leading_mentions,
)
from kazsocial.modules.runtime.ports import NetworkWebhookReply
from kazsocial.modules.security.ports import addressed_as
from kazsocial.modules.storage.ports import CouldNotTell, RouteKind, could_not_tell, tenant_active

logger = logging.getLogger(__name__)

#: The one answer for an unknown key, a closed address, a bad signature and a
#: challenge that is not one.
_REFUSED = NetworkWebhookReply(status=401, body=b"refused")
_AGAIN = NetworkWebhookReply(status=503, body=b"try again")

#: What a report that names no account does on every account whose own secret
#: signed it: a deletion only takes away, and a block only stops sending. A
#: message, an unblock and a failed send are never guessed.
_EVERY_ACCOUNT = frozenset(
    {EventEffect.DELETES, EventEffect.DELETES_PERSON, EventEffect.BLOCKS})

#: The longest answer a network may make for one delivery.
_MAX_ANSWER = 4_096

#: The longest one account's signature or challenge may take, the longest all
#: the work of one account's items may take, the longest a network's adapter may
#: take to read a delivery or answer it, and how many accounts are at work at once.
_VERIFY_WAIT_S = 10.0
_ACCOUNT_WAIT_S = 20.0
_ADAPTER_WAIT_S = 10.0
_AT_ONCE = 4

#: Challenge work still ending after its answer was given, held until it ends.
_LEFT: set = set()


def _digest(key: str) -> bytes:
    return hashlib.sha256(key.encode()).digest()


def _routes(host):
    routes = host._routes
    if routes is None:
        raise ConfigError(
            "Webhook addresses need the tenant routes. عناوين خطافات الويب تحتاج توجيه الجهات.",
        )
    return routes


async def _webhook_account(host, ctx, account_id):
    account = await host._conversations.get_account(ctx, account_id)
    if host._guard(str(account.network)) != "webhook":
        raise PolicyRefused(
            "This network does not receive webhooks. هذه الشبكة لا تستقبل خطافات.",
            policy_id="runtime.intake",
        )
    return account


async def _move(host, ctx, account_id, digest: bytes | None) -> bool:
    """Point the account at *digest*. The address it left is closed when no account uses it.

    The store does both in one transaction, so a join and a close cannot cross.
    """
    return await host._conversations.set_webhook_address(ctx, account_id, digest) is not None


async def open_address(host, ctx, account_id) -> str:
    account = await _webhook_account(host, ctx, account_id)
    key = secrets.token_urlsafe(32)
    # The route first: an account never names an address that routes nowhere.
    await _routes(host).add(ctx, RouteKind.NETWORK_WEBHOOK, _digest(key).hex())
    await _move(host, ctx, account.id, _digest(key))
    return key


async def join_address(host, ctx, account_id, key: str) -> None:
    account = await _webhook_account(host, ctx, account_id)
    served = await host._conversations.accounts_at_webhook(ctx, _digest(key))
    if not served or any(str(other.network) != str(account.network) for other in served):
        raise PolicyRefused(
            "That address does not serve this organisation's accounts of this platform. "
            "هذا العنوان لا يخدم حسابات جهتك على هذه المنصة.",
            policy_id="runtime.intake",
        )
    await _move(host, ctx, account.id, _digest(key))


async def close_address(host, ctx, account_id) -> bool:
    return await _move(host, ctx, account_id, None)


@dataclass(frozen=True, slots=True)
class _Way:
    """One address, read: its organisation, platform and accounts."""

    ctx: Context
    adapter: object
    accounts: tuple
    network: str
    #: False for a suspended organisation: only what people withdraw is taken.
    active: bool


@dataclass(slots=True)
class _Tally:
    """What the accounts' tasks have done so far, so that a late failure keeps it."""

    taken: int = 0
    short: int = 0
    again: bool = False
    #: A message or event was taken for an active organisation.
    took: bool = False


async def receive(
    host, key: str, method: str, query: Mapping[str, str],
    headers: Mapping[str, str], body: bytes,
) -> NetworkWebhookReply:
    """Never raises for a delivery: what could not be done is answered 503."""
    try:
        return await _receive(host, key, method, query, headers, body)
    except Exception as exc:
        logger.warning("A network webhook was not handled: %s", type(exc).__name__)
        return _AGAIN


def _lowered(headers: Mapping[str, str]) -> dict[str, str] | None:
    """Header names in lower case, or None when two names differ only in case."""
    found = {str(name).lower(): value for name, value in headers.items()}
    return found if len(found) == len(headers) else None


async def _open(host, key) -> _Way | None:
    """The address of *key*, or None when it serves nothing that can be verified."""
    if not isinstance(key, str) or not key:
        return None
    digest = _digest(key)
    found = await _routes(host).resolve_state(RouteKind.NETWORK_WEBHOOK, digest.hex())
    if found is None:
        return None
    tenant_id, active = found
    ctx = Context(
        tenant_id=tenant_id, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="network-webhook",
    )
    accounts = await host._conversations.accounts_at_webhook(ctx, digest)
    if not accounts:
        return None
    network = str(accounts[0].network)
    accounts = tuple(item for item in accounts if str(item.network) == network)
    if host._guard(network) != "webhook":
        return None
    adapter = host._registry.network(network)
    if not isinstance(
        getattr(adapter, "WEBHOOK_CHALLENGE", None), BodyChallenge | None,
    ) or not isinstance(getattr(adapter, "WEBHOOK_ANSWER", None), DeliveryAnswer | None):
        logger.warning("A network declares a webhook need the core does not know.")
        return None
    return _Way(ctx, adapter, accounts, network, active)


async def _receive(host, key, method, query, headers, body) -> NetworkWebhookReply:
    way = await _open(host, key)
    if way is None:
        return _REFUSED
    gate = asyncio.Semaphore(_AT_ONCE)
    with addressed_as(address_of(host._webhook_url, key)):
        if str(method).upper() in ("GET", "HEAD") or not body:
            return await _challenge(host, way, query, gate) if way.active else _REFUSED
        headers = _lowered(headers)
        if headers is None:
            return _REFUSED
        challenge = getattr(way.adapter, "WEBHOOK_CHALLENGE", None)
        fields = None if challenge is None else challenge.read(body, headers)
        if fields is not None:
            if not way.active:
                return _REFUSED
            return await _body_challenge(host, way, headers, body, fields, gate)
        return await _deliver(host, way, headers, body, gate)


async def _proved_by_one(accounts, ask, gate) -> NetworkWebhookReply:
    """The reply of the first account *ask* answers for, without waiting for the rest.

    One that could not be asked, with no answer from any, means: send again.
    """
    async def one(account):
        async with gate:
            return await asyncio.wait_for(ask(account), _VERIFY_WAIT_S)

    def ended(task) -> None:
        _LEFT.discard(task)
        if not task.cancelled():
            task.exception()

    tasks = [asyncio.create_task(one(account)) for account in accounts]
    unread = False
    try:
        for done in asyncio.as_completed(tasks):
            try:
                reply = await done
            except Exception as exc:  # one account never costs the others
                if not isinstance(exc, CouldNotTell):
                    logger.warning(
                        "A network webhook's challenge was not checked: %s", type(exc).__name__)
                unread = True
                continue
            if reply is not None:
                return reply
    finally:
        # Cancelled and not awaited: one slow to end holds no answer back.
        for task in tasks:
            task.cancel()
            _LEFT.add(task)
            task.add_done_callback(ended)
    if unread:
        raise CouldNotTell("the challenge's secret")
    return _REFUSED


async def _body_challenge(host, way, headers, body, fields, gate) -> NetworkWebhookReply:
    """Answered only for an open account, after the platform's proof was verified.

    The proof is the body's signature, or the account's own token in the body.
    """
    ctx, adapter = way.ctx, way.adapter
    challenge = adapter.WEBHOOK_CHALLENGE

    async def ask(account):
        if not await host._operational(ctx, account):
            return None
        if challenge.token_field:
            proved = await _token_proves(
                host, ctx, adapter, account, fields.get(challenge.token_field))
        else:
            proved = await host._verified(ctx, account, adapter, headers, body)
        said = challenge.answer(fields) if proved else None
        if said is None:
            return None
        return NetworkWebhookReply(
            status=200, body=said[0], headers={"content-type": said[1]}, challenge=True)

    return await _proved_by_one(way.accounts, ask, gate)


async def _token_proves(host, ctx, adapter, account, sent) -> bool:
    if account.webhook_challenge_ref is None or not isinstance(sent, str) or not sent:
        return False
    found = False
    for token in await host._webhook_secrets(ctx, account.webhook_challenge_ref, adapter):
        found |= hmac.compare_digest(
            sent.encode("utf-8", "surrogatepass"), token.encode("utf-8"))
    return found


async def _challenge(host, way, query, gate) -> NetworkWebhookReply:
    ctx, adapter = way.ctx, way.adapter

    async def ask(account):
        if not await host._operational(ctx, account, delivery=True):
            return None
        signing = (None,) if account.webhook_secret_ref is None else (
            await host._webhook_secrets(ctx, account.webhook_secret_ref, adapter))
        asked = ("",) if account.webhook_challenge_ref is None else (
            await host._webhook_secrets(ctx, account.webhook_challenge_ref, adapter))
        for secret, token in itertools.product(signing, asked):
            signed = contextlib.nullcontext() if secret is None else verifying_with(secret)
            with signed, answering_with(token):
                echo = await adapter.accept_challenge(dict(query))
            if echo is not None:
                return NetworkWebhookReply(
                    status=200, body=str(echo).encode(),
                    headers={"content-type": "text/plain; charset=utf-8"},
                    challenge=True,
                )
        return None

    return await _proved_by_one(way.accounts, ask, gate)


def _names_someone(words: str, items) -> bool:
    """True when *words* carry a sender's id, name or message."""
    return any(
        len(value) >= 4 and value in words
        for item in items
        for value in (item.external_user_id, item.handle, item.display_name, item.text)
    )


async def _verify(host, way: _Way, headers, body, gate) -> tuple[dict, set]:
    """The accounts whose secret signed the body, and those that could not be checked.

    Both by the platform's id.
    """
    signed: dict[str, object] = {}
    unread: set[str] = set()

    async def one(account) -> None:
        try:
            async with gate:
                proved = await asyncio.wait_for(
                    host._verified(way.ctx, account, way.adapter, headers, body), _VERIFY_WAIT_S)
        except Exception as exc:  # not checked is as unknown as not readable
            if not isinstance(exc, CouldNotTell):
                logger.warning(
                    "A network webhook's signature was not checked: %s", type(exc).__name__)
            unread.add(account.external_id)
            return
        if proved:
            signed[account.external_id] = account

    await asyncio.gather(*map(one, way.accounts))
    return signed, unread


def _live(account) -> bool:
    return account.status is not AccountStatus.DISCONNECTED


def _asks_to_stop(item) -> bool:
    """By the common words alone, which are no organisation's."""
    return isinstance(item.text, str) and any(
        is_opt_out_request(said)
        for said in (item.text, without_leading_mentions(item.text)))


def _decide(host, way, signed, unread, received):
    """Which account each item is for.

    Returns the items to take in and the requests to stop to record, each by
    account and place in the delivery, the places nobody takes, and whether the
    platform must send again.
    """
    given: dict[str, list] = {name: [] for name in signed}
    #: What is only honoured: requests to stop and edits that withdraw words.
    withdrawn: dict[str, list] = {name: [] for name in signed}
    dropped: set[int] = set()
    again = guessed = False
    # A report that names no account can be only for an address's one account.
    alone = len(way.accounts) == 1 and not way.accounts[0].address_shared
    for mark, item in enumerate(received):
        name = item.external_account_id
        if name:
            if name in signed:
                given[name].append((mark, item))
            elif name in unread:
                again = True
            else:  # nobody's here
                dropped.add(mark)
            continue
        effect = host._effect(way.adapter, item)
        if alone or effect in _EVERY_ACCOUNT:
            again = again or bool(unread)
            if not alone and effect is EventEffect.BLOCKS:
                # No name is copied to an account the person may never have met.
                item = replace(item, handle="", display_name="")
            for each in signed:
                given[each].append((mark, replace(item, external_account_id=each)))
            continue
        dropped.add(mark)
        guessed = True
        if effect is not None:
            continue
        bare = replace(item, handle="", display_name="")
        stop, edit = _asks_to_stop(item), item.edited_at is not None
        again = again or ((stop or edit) and bool(unread))
        for each in signed:
            if stop:
                # The request alone: no edit, so no row about a message.
                withdrawn[each].append(replace(bare, external_account_id=each, edited_at=None))
            if edit:
                # The message of that id and author loses its words. The new
                # ones are not passed on.
                withdrawn[each].append(replace(bare, external_account_id=each, text=""))
    if guessed:
        logger.warning(
            "A report names no account and this webhook address has served several, so it "
            "was not stored. This platform needs an address per account: open a new one.")
    return given, withdrawn, dropped, again


async def _changed(host, way, account) -> bool:
    """The organisation or the account stopped taking in since this delivery was opened.

    Then what was not stored was not dropped by anybody's choice: the platform
    sends it again, and the next delivery is answered by the state it finds.
    """
    database = host._database()
    if way.active and database is not None and not await tenant_active(database, way.ctx):
        return True
    return _live(account) and not _live(
        await host._conversations.get_account(way.ctx, account.id))


async def _take_in(host, way, account, given, withdrawn, tally: _Tally, dropped, kept) -> None:
    """One account's items: what takes away first, then what is stored, then what was refused."""
    ctx, adapter = way.ctx, way.adapter
    if withdrawn:
        applied = await host._conversations.honour_reports(
            ctx, account.id, tuple(withdrawn)) or 0
        if not way.active:
            # Nothing else would say that a suspended organisation took it.
            tally.taken += applied
    items, refused = [], []
    for mark, item in given:
        try:
            host._check_item(account, adapter, item)
        except (PolicyRefused, ConfigError, RefusedBeforeEffect) as exc:
            if could_not_tell(exc):
                tally.again = True
                kept.add(mark)
                continue
            if isinstance(exc, RefusedBeforeEffect) and exc.reason != "unregistered_interaction":
                raise
            dropped.add(mark)
            refused.append(item)
            continue
        kept.add(mark)
        items.append(item)
    if items:
        try:
            count = await host._take(ctx, account, adapter, tuple(items), way.active)
        except Exception as exc:  # what was refused still withdraws
            logger.warning("A webhook's items were not stored: %s", type(exc).__name__)
            tally.again = True
        else:
            tally.taken += count
            tally.short += max(len(items) - count, 0)
            tally.took = tally.took or bool(count and way.active)
            if count < len(items) and await _changed(host, way, account):
                tally.again = True
    # After the storing: the other way round, the words just withdrawn would be stored again.
    if refused:
        await host._withdrawals(ctx, account, adapter, refused)


async def _deliver(host, way, headers, body, gate) -> NetworkWebhookReply:
    signed, unread = await _verify(host, way, headers, body, gate)
    if not signed:
        if unread:
            raise CouldNotTell("the webhook secret")
        return _REFUSED
    received = tuple(await asyncio.wait_for(
        way.adapter.receive(headers, body), _ADAPTER_WAIT_S))
    given, withdrawn, dropped, again = _decide(host, way, signed, unread, received)
    tally = _Tally(again=again)
    kept: set[int] = set()

    async def one(name: str) -> None:
        try:
            async with gate:
                await asyncio.wait_for(_take_in(
                    host, way, signed[name], given[name], withdrawn[name], tally, dropped, kept,
                ), _ACCOUNT_WAIT_S)
        except Exception as exc:  # one account never costs the others
            logger.warning("A webhook's items were not handled: %s", type(exc).__name__)
            tally.again = True

    await asyncio.gather(*(one(name) for name in signed if given[name] or withdrawn[name]))
    # One that any account kept was not dropped.
    lost = len(dropped - kept) + tally.short
    if lost:
        logger.warning("%d webhook items were dropped.", lost)
    reply = NetworkWebhookReply(
        status=503 if tally.again else 200, body=b"try again" if tally.again else b"",
        taken=tally.taken, dropped=lost,
    )
    if tally.again:
        return reply
    # A suspended organisation and nothing of it withdrawn: refused, so that a
    # message is not taken for delivered.
    if not way.active and not tally.taken:
        return _REFUSED
    try:
        make = getattr(way.adapter, "answer_delivery", None) if tally.took else None
        made = None if make is None else await asyncio.wait_for(
            make(headers, body), _ADAPTER_WAIT_S)
    except Exception as exc:  # what was stored is still counted
        logger.warning("A network's answer to a delivery was not made: %s", type(exc).__name__)
        return replace(reply, status=503, body=b"try again")
    if made is not None:
        if (
            isinstance(made, DeliveryAnswer) and len(made.words) <= _MAX_ANSWER
            and not _names_someone(made.words, received)
        ):
            return replace(
                reply, body=made.words.encode(), headers={"content-type": made.content_type})
        logger.warning("A network's answer to a delivery was not given out.")
    # Headers on a delivery's reply are an answer the network made for it.
    answer = getattr(way.adapter, "WEBHOOK_ANSWER", None)
    if answer is None:
        return reply
    return replace(
        reply, body=answer.words.encode(), headers={"content-type": answer.content_type})
