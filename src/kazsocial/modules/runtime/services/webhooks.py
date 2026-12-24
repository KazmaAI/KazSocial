"""The way in for a network's webhook: one address, one call, any web framework.

An address is a secret path. Its key is made once and only its digest is kept,
on the accounts it serves and in the tenant routes, which name the organisation
before anything else is known. One address may serve several accounts of one
organisation on one platform, because a platform may put several of them in one
body. A platform account is held by one organisation on an installation. An item
that names an account goes to its holder, and only when that account's own
secret signed the body.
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
from dataclasses import dataclass, field, replace
from uuid import UUID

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
from kazsocial.modules.storage.ports import CouldNotTell, RouteKind, could_not_tell

logger = logging.getLogger(__name__)

#: The one answer for an unknown key, a closed address, a bad signature and a
#: challenge that is not one.
_REFUSED = NetworkWebhookReply(status=401, body=b"refused")
_AGAIN = NetworkWebhookReply(status=503, body=b"try again")

#: What a report that names no account does on every account whose own secret
#: signed it: a deletion only takes away, and a block only stops sending.
_EVERY_ACCOUNT = frozenset(
    {EventEffect.DELETES, EventEffect.DELETES_PERSON, EventEffect.BLOCKS})

#: The longest answer a network may make for one delivery.
_MAX_ANSWER = 4_096

#: The longest each step may take: one address to be read, one account to prove a
#: body, one account's items to be stored, one call of the adapter. Each account
#: has its own, so that one's wait never takes another's time. A wait that ends
#: is not an answer.
_VERIFY_WAIT_S = 10.0
_STORE_WAIT_S = 20.0
_ADAPTER_WAIT_S = 10.0
#: How many of one request's accounts are worked on at once. Each may hold a
#: database connection.
_AT_ONCE = 4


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

    key: str
    ctx: Context
    adapter: object
    accounts: tuple
    network: str
    #: False for a suspended organisation: only what people withdraw is applied.
    open: bool = True


@dataclass(slots=True)
class _Proof:
    """What one address's accounts proved of one body, and what is theirs of it."""

    way: _Way
    #: The accounts whose own secret signed the body, by the platform's id.
    signed: dict[str, object]
    #: The accounts whose secret could not be read, or was not checked in time.
    unread: dict[str, object]
    #: Each item handed to an account, with its place in the delivery.
    reports: list = field(default_factory=list)
    #: Reports that name no account and are not stored, by the signed account
    #: that records a request to stop among them.
    stops: dict[str, list] = field(default_factory=dict)


@dataclass(slots=True)
class _Tally:
    """What was stored, counted as each account ends, so no timeout loses it."""

    taken: int = 0
    short: int = 0
    again: bool = False
    took: _Way | None = None


async def _within(gate: asyncio.Semaphore, seconds: float, ask):
    """``ask()``, in its own time, which starts when its turn comes."""
    async with gate:
        return await asyncio.wait_for(ask(), seconds)


async def _first_proved(asks) -> tuple[NetworkWebhookReply | None, list]:
    """A proved challenge as soon as one of *asks* has it, else what each ended with."""
    tasks = [asyncio.ensure_future(ask) for ask in asks]
    try:
        for done in asyncio.as_completed(tasks):
            try:
                reply = await done
            except Exception:
                continue
            if isinstance(reply, NetworkWebhookReply) and reply.challenge and reply.status == 200:
                return reply, []
        return None, await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def receive_shared(
    host, keys, method: str, query: Mapping[str, str],
    headers: Mapping[str, str], body: bytes,
) -> NetworkWebhookReply:
    """One request for every address served at one URL, and one combined answer."""
    try:
        return await _receive_shared(
            host, tuple(dict.fromkeys(keys)), method, query, headers, body)
    except Exception as exc:
        logger.warning("A network webhook was not handled: %s", type(exc).__name__)
        return _AGAIN


async def _receive_shared(host, keys, method, query, headers, body) -> NetworkWebhookReply:
    if str(method).upper() in ("GET", "HEAD") or not body:
        proved, ended = await _first_proved(
            receive(host, key, method, query, headers, body) for key in keys)
        if proved is not None:
            return proved
        for reply in ended:
            if isinstance(reply, BaseException):
                raise reply
        return _AGAIN if any(reply.status == 503 for reply in ended) else _REFUSED
    lowered = _lowered(headers)
    if lowered is None:
        return _REFUSED
    gate = asyncio.Semaphore(_AT_ONCE)

    async def look(key):
        way = await asyncio.wait_for(_open(host, key), _VERIFY_WAIT_S)
        if way is None:
            return None
        with addressed_as(address_of(host._webhook_url, key)):
            fields = _challenge_fields(way, lowered, body)
            if fields is not None:
                return await _body_challenge(host, way, lowered, body, fields, gate)
            return await _verify(host, way, lowered, body, gate)

    # Every address is verified before anything is stored.
    proved, ended = await _first_proved(look(key) for key in keys)
    if proved is not None:
        return proved
    proofs: list[_Proof] = []
    lost = False
    for found in ended:
        if isinstance(found, _Proof):
            proofs.append(found)
        elif isinstance(found, Exception):  # it is not known what this address holds
            logger.warning("A network webhook was not handled: %s", type(found).__name__)
            lost = True
        elif isinstance(found, BaseException):
            raise found
    return await _hand_out(host, proofs, lowered, body, lost, len(keys) == 1, gate)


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
    routes = _routes(host)
    tenant_id = await routes.resolve(RouteKind.NETWORK_WEBHOOK, digest.hex())
    active = tenant_id is not None
    if not active:
        tenant_id = await routes.resolve_suspended(RouteKind.NETWORK_WEBHOOK, digest.hex())
    if tenant_id is None:
        return None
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
    return _Way(key, ctx, adapter, accounts, network, active)


def _challenge_fields(way: _Way, headers, body):
    challenge = getattr(way.adapter, "WEBHOOK_CHALLENGE", None)
    return None if challenge is None else challenge.read(body, headers)


async def _receive(host, key, method, query, headers, body) -> NetworkWebhookReply:
    way = await asyncio.wait_for(_open(host, key), _VERIFY_WAIT_S)
    if way is None:
        return _REFUSED
    gate = asyncio.Semaphore(_AT_ONCE)
    with addressed_as(address_of(host._webhook_url, key)):
        if str(method).upper() in ("GET", "HEAD") or not body:
            if not way.open:
                return _REFUSED
            return await _challenge(host, way, query, gate)
        headers = _lowered(headers)
        if headers is None:
            return _REFUSED
        fields = _challenge_fields(way, headers, body)
        if fields is not None:
            return await _body_challenge(host, way, headers, body, fields, gate)
        proof = await _verify(host, way, headers, body, gate)
        return await _hand_out(host, [proof], headers, body, False, True, gate)


async def _proved_by_one(accounts, ask, gate) -> NetworkWebhookReply:
    """Each account side by side; the first that proves the challenge answers it."""
    proved, ended = await _first_proved(
        _within(gate, _VERIFY_WAIT_S, lambda account=account: ask(account))
        for account in accounts)
    if proved is not None:
        return proved
    unread = False
    for found in ended:
        if isinstance(found, (CouldNotTell, TimeoutError)):
            unread = True
        elif isinstance(found, BaseException):
            raise found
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

    if not way.open:
        return _REFUSED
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


async def _verify(host, way: _Way, headers, body, gate) -> _Proof:
    proof = _Proof(way, {}, {})

    async def one(account) -> None:
        try:
            if await _within(gate, _VERIFY_WAIT_S, lambda: host._verified(
                    way.ctx, account, way.adapter, headers, body)):
                proof.signed[account.external_id] = account
        except Exception as exc:  # not checked is as unknown as not readable
            if not isinstance(exc, CouldNotTell):
                logger.warning(
                    "A network webhook's signature was not checked: %s", type(exc).__name__)
            proof.unread[account.external_id] = account

    await asyncio.gather(*map(one, way.accounts))
    return proof


def _live(account) -> bool:
    return account.status is not AccountStatus.DISCONNECTED


def _unnamed(item):
    return replace(item, handle="", display_name="")


def _asks_to_stop(item) -> bool:
    """By the common words alone, which are no organisation's."""
    return isinstance(item.text, str) and any(
        is_opt_out_request(said)
        for said in (item.text, without_leading_mentions(item.text)))


async def _holders(host, proofs, received, gate) -> dict:
    """Whether each organisation holds each account the items name, asked as itself.

    None when it could not be read.
    """
    async def one(proof, name):
        try:
            held = await _within(gate, _VERIFY_WAIT_S, lambda: host._conversations.holds_account(
                proof.way.ctx, proof.way.network, name))
        except Exception as exc:
            logger.warning("A platform account's holder was not read: %s", type(exc).__name__)
            held = None
        return (id(proof), name), held

    return dict(await asyncio.gather(*(
        one(proof, name)
        for proof in proofs
        for name in {item.external_account_id for item in received.get(proof.way.network, ())}
        if name in proof.signed or name in proof.unread
    )))


def _decide(host, proofs, received, holds, lost: bool, single: bool, dropped: set) -> bool:
    """Put each item on the accounts it is for. True when it must be sent again.

    *lost* says that an address could not be looked at. *single* says that the
    URL serves one key.
    """
    again = contested = False
    unread_any = lost or any(proof.unread for proof in proofs)
    for network, items in received.items():
        here = [proof for proof in proofs if proof.way.network == network]
        # The one account a report that names none can only be for.
        only = [
            proof for proof in here
            if single and len(proof.way.accounts) == 1 and proof.signed
        ]
        for position, item in enumerate(items):
            mark = (network, position)
            effect = host._effect(here[0].way.adapter, item)
            name = item.external_account_id
            if not name:
                if effect in _EVERY_ACCOUNT:
                    again = again or unread_any
                    if effect is EventEffect.BLOCKS:
                        # No name is copied to an account the person may never have met.
                        item = _unnamed(item)
                    for proof in here:
                        proof.reports.extend(
                            (mark, replace(item, external_account_id=each))
                            for each in proof.signed)
                elif only:
                    for proof in only:
                        proof.reports.extend(
                            (mark, replace(item, external_account_id=each))
                            for each in proof.signed)
                else:
                    # Stored by nobody. A request to stop only takes away, so each
                    # account that signed records it by its own path.
                    dropped.add(mark)
                    if effect is None:
                        again = again or (unread_any and _asks_to_stop(item))
                        for proof in here:
                            for each in proof.signed:
                                proof.stops.setdefault(each, []).append(
                                    _unnamed(replace(item, external_account_id=each)))
                continue
            chosen = [
                proof for proof in here
                if name in proof.signed and holds.get((id(proof), name)) is True
            ]
            if not chosen:
                # Whose it is may be what could not be read: then it is sent again.
                unknown = lost or any(
                    (name in proof.signed and holds.get((id(proof), name)) is None)
                    or (name in proof.unread and (
                        holds.get((id(proof), name)) is not False
                        or (effect in _EVERY_ACCOUNT and not _live(proof.unread[name]))))
                    for proof in here)
                again = again or unknown
                contested = contested or any(
                    name in proof.signed and _live(proof.signed[name])
                    and holds.get((id(proof), name)) is False for proof in here)
                # A disconnected account holds nothing and takes no message in,
                # and still honours what is withdrawn from what it kept.
                chosen = [
                    proof for proof in here
                    if name in proof.signed and not _live(proof.signed[name])
                ]
                if not chosen and not unknown:
                    dropped.add(mark)
            for proof in chosen:
                proof.reports.append((mark, item))
    if contested:
        logger.warning(
            "A report named a platform account that two organisations connected before one "
            "held it, so it goes to neither. Disconnect it in one of them.")
    return again


async def _store(host, proof: _Proof, gate, tally: _Tally, dropped: set, kept: set) -> None:
    """One organisation's items, each account in its own time."""
    ctx, adapter = proof.way.ctx, proof.way.adapter
    groups: dict[str, list] = {}
    refused: dict[str, list] = {}
    for mark, item in proof.reports:
        account = proof.signed[item.external_account_id]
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
            refused.setdefault(account.external_id, []).append(item)
            continue
        kept.add(mark)
        groups.setdefault(account.external_id, []).append(item)

    async def one(external_id: str) -> None:
        account = proof.signed[external_id]
        items = groups.get(external_id)
        async with gate:
            # First what is stored, then what was refused withdraws: the other
            # way round, the words just withdrawn would be stored again.
            if items:
                try:
                    count = await asyncio.wait_for(
                        host._take(ctx, account, adapter, tuple(items), True), _STORE_WAIT_S)
                except Exception as exc:  # one account never costs the others
                    logger.warning("A webhook's items were not stored: %s", type(exc).__name__)
                    tally.again = True
                else:
                    tally.taken += count
                    tally.short += len(items) - count
                    if count and proof.way.open:
                        tally.took = tally.took or proof.way
            if external_id in refused:
                try:
                    await asyncio.wait_for(host._withdrawals(
                        ctx, account, adapter, refused[external_id]), _STORE_WAIT_S)
                except Exception as exc:  # asked again, so that no opt-out is lost
                    logger.warning(
                        "A refused item's withdrawal was not kept: %s", type(exc).__name__)
                    tally.again = True

    await asyncio.gather(*map(one, dict.fromkeys((*groups, *refused))))


async def _record_stops(host, proofs, tally: _Tally) -> None:
    """The requests to stop among reports that name no account, beside the storing."""
    gate = asyncio.Semaphore(_AT_ONCE)

    async def one(proof, external_id: str, items: list) -> None:
        try:
            await _within(gate, _STORE_WAIT_S, lambda: host._conversations.record_stop(
                proof.way.ctx, proof.signed[external_id].id, tuple(items)))
        except Exception as exc:
            logger.warning("A request to stop was not kept: %s", type(exc).__name__)
            tally.again = True

    await asyncio.gather(*(
        one(proof, external_id, items)
        for proof in proofs for external_id, items in proof.stops.items()))


async def _hand_out(
    host, proofs: list[_Proof], headers, body: bytes, lost: bool, single: bool, gate,
) -> NetworkWebhookReply:
    proofs = [proof for proof in proofs if proof.signed or proof.unread]
    heard = {proof.way.network for proof in proofs if proof.signed}
    # A platform none of whose organisations proved the body has its items unread
    # here, so they cannot be told apart. Elsewhere each report says for itself
    # whether what could not be read may be its holder.
    again = any(proof.way.network not in heard for proof in proofs)
    if not heard:
        if again or lost:
            raise CouldNotTell("the webhook secret")
        return _REFUSED
    received: dict[str, tuple] = {}
    for proof in proofs:
        if proof.signed and proof.way.network not in received:
            received[proof.way.network] = tuple(await asyncio.wait_for(
                proof.way.adapter.receive(headers, body), _ADAPTER_WAIT_S))
    holds = await _holders(host, proofs, received, gate)
    dropped: set = set()
    kept: set = set()
    again = _decide(host, proofs, received, holds, lost, single, dropped) or again
    tally = _Tally()

    async def store(proof) -> None:
        try:
            await _store(host, proof, gate, tally, dropped, kept)
        except Exception as exc:  # one organisation never costs the others
            logger.warning("A network webhook was not handled: %s", type(exc).__name__)
            tally.again = True

    await asyncio.gather(_record_stops(host, proofs, tally), *map(store, proofs))
    again = again or tally.again
    # One that any account kept was not dropped.
    lost_items = len(dropped - kept) + tally.short
    if lost_items:
        logger.warning("%d webhook items were dropped.", lost_items)
    reply = NetworkWebhookReply(
        status=503 if again else 200, body=b"try again" if again else b"",
        taken=tally.taken, dropped=lost_items,
    )
    if again:
        return reply
    signed = [proof.way for proof in proofs if proof.signed]
    open_ways = [way for way in signed if way.open]
    # Nothing but suspended organisations, and nothing of theirs was withdrawn:
    # refused, as before, so that a message is not taken for delivered.
    if not open_ways and not tally.taken:
        return _REFUSED
    way = tally.took or (open_ways or signed)[0]
    make = None if tally.took is None else getattr(way.adapter, "answer_delivery", None)
    made = None if make is None else await asyncio.wait_for(
        make(headers, body), _ADAPTER_WAIT_S)
    if made is not None:
        if (
            isinstance(made, DeliveryAnswer) and len(made.words) <= _MAX_ANSWER
            and not _names_someone(made.words, received[way.network])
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
