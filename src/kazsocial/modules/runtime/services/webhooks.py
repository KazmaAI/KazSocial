"""The way in for a network's webhook: one address, one call, any web framework.

An address is a secret path. Its key is made once and only its digest is kept,
on the accounts it serves and in the tenant routes, which name the organisation
before anything else is known. One address may serve several accounts of one
organisation on one platform, because a platform may put several of them in one
body. Each item goes to the account it names, and only to an account whose own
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
    AccountStatus, EventEffect, answering_with, verifying_with,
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
#: signed it: a deletion only takes away, and a block only stops sending. A
#: message, an unblock and a failed send are never guessed.
_EVERY_ACCOUNT = frozenset(
    {EventEffect.DELETES, EventEffect.DELETES_PERSON, EventEffect.BLOCKS})

#: The longest answer a network may make for one delivery.
_MAX_ANSWER = 4_096

#: The longest one address may take to be read and then to prove a body, and one
#: organisation's items to be stored. Each has its own, side by side, so that one
#: organisation's wait never holds up another. A wait that ends is not an answer.
_VERIFY_WAIT_S = 10.0
_STORE_WAIT_S = 20.0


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


@dataclass(slots=True)
class _Proof:
    """What one address's accounts proved of one body, and what is theirs of it."""

    way: _Way
    #: The accounts whose own secret signed the body, by the platform's id.
    signed: dict[str, object]
    #: The accounts whose secret could not be read.
    unread: dict[str, object]
    #: Each item handed to an account, with its place in the delivery.
    reports: list = field(default_factory=list)
    #: Messages given to no account: only what they withdraw is honoured.
    said: list = field(default_factory=list)
    #: The signature was not checked for every account in time.
    late: bool = False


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
        again = False
        for reply in await asyncio.gather(*(
            asyncio.wait_for(
                receive(host, key, method, query, headers, body), _VERIFY_WAIT_S)
            for key in keys
        ), return_exceptions=True):
            if isinstance(reply, TimeoutError):
                again = True
                continue
            if isinstance(reply, BaseException):
                raise reply
            if reply.challenge and reply.status == 200:
                return reply
            again = again or reply.status == 503
        return _AGAIN if again else _REFUSED
    lowered = _lowered(headers)
    if lowered is None:
        return _REFUSED

    async def look(key):
        way = await asyncio.wait_for(_open(host, key), _VERIFY_WAIT_S)
        if way is None:
            return None
        with addressed_as(address_of(host._webhook_url, key)):
            fields = _challenge_fields(way, lowered, body)
            if fields is not None:
                return await asyncio.wait_for(
                    _body_challenge(host, way, lowered, body, fields), _VERIFY_WAIT_S)
            return await _verify(host, way, lowered, body)

    # Every address is verified before anything is stored: whose an item is
    # depends on all of them.
    proofs: list[_Proof] = []
    lost = shut = False
    for found in await asyncio.gather(*map(look, keys), return_exceptions=True):
        if isinstance(found, _Proof):
            proofs.append(found)
        elif isinstance(found, NetworkWebhookReply):
            if found.status == 200:
                return found
            shut = True
        elif found is None:
            # Suspended, closed or off: whose its accounts are is not asked.
            shut = True
        elif isinstance(found, Exception):  # it is not known what this address holds
            logger.warning("A network webhook was not handled: %s", type(found).__name__)
            lost = True
        else:
            raise found
    return await _hand_out(host, proofs, lowered, body, lost, shut)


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
    tenant_id = await _routes(host).resolve(RouteKind.NETWORK_WEBHOOK, digest.hex())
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
    return _Way(key, ctx, adapter, accounts, network)


def _challenge_fields(way: _Way, headers, body):
    challenge = getattr(way.adapter, "WEBHOOK_CHALLENGE", None)
    return None if challenge is None else challenge.read(body, headers)


async def _receive(host, key, method, query, headers, body) -> NetworkWebhookReply:
    way = await _open(host, key)
    if way is None:
        return _REFUSED
    with addressed_as(address_of(host._webhook_url, key)):
        if str(method).upper() in ("GET", "HEAD") or not body:
            return await _challenge(host, way.ctx, way.adapter, way.accounts, query)
        headers = _lowered(headers)
        if headers is None:
            return _REFUSED
        fields = _challenge_fields(way, headers, body)
        if fields is not None:
            return await _body_challenge(host, way, headers, body, fields)
        proof = await _verify(host, way, headers, body)
        return await _hand_out(host, [proof], headers, body, False)


async def _body_challenge(host, way, headers, body, fields) -> NetworkWebhookReply:
    """Answered only for an open account, after the platform's proof was verified.

    The proof is the body's signature, or the account's own token in the body.
    """
    ctx, adapter, accounts = way.ctx, way.adapter, way.accounts
    challenge = adapter.WEBHOOK_CHALLENGE
    unread = False
    for account in accounts:
        if not await host._operational(ctx, account):
            continue
        try:
            if challenge.token_field:
                proved = await _token_proves(
                    host, ctx, adapter, account, fields.get(challenge.token_field))
            else:
                proved = await host._verified(ctx, account, adapter, headers, body)
        except CouldNotTell:
            unread = True
            continue
        if not proved:
            continue
        said = challenge.answer(fields)
        if said is None:
            return _REFUSED
        return NetworkWebhookReply(
            status=200, body=said[0], headers={"content-type": said[1]}, challenge=True)
    if unread:
        raise CouldNotTell("the challenge's secret")
    return _REFUSED


async def _token_proves(host, ctx, adapter, account, sent) -> bool:
    if account.webhook_challenge_ref is None or not isinstance(sent, str) or not sent:
        return False
    found = False
    for token in await host._webhook_secrets(ctx, account.webhook_challenge_ref, adapter):
        found |= hmac.compare_digest(
            sent.encode("utf-8", "surrogatepass"), token.encode("utf-8"))
    return found


async def _challenge(host, ctx, adapter, accounts, query) -> NetworkWebhookReply:
    unread = False
    for account in accounts:
        if not await host._operational(ctx, account, delivery=True):
            continue
        try:
            signing = (None,) if account.webhook_secret_ref is None else (
                await host._webhook_secrets(ctx, account.webhook_secret_ref, adapter))
            asked = ("",) if account.webhook_challenge_ref is None else (
                await host._webhook_secrets(ctx, account.webhook_challenge_ref, adapter))
        except CouldNotTell:
            unread = True
            continue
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
    if unread:
        raise CouldNotTell("the challenge's secret")
    return _REFUSED


def _names_someone(words: str, items) -> bool:
    """True when *words* carry a sender's id, name or message."""
    return any(
        len(value) >= 4 and value in words
        for item in items
        for value in (item.external_user_id, item.handle, item.display_name, item.text)
    )


async def _verify(host, way: _Way, headers, body) -> _Proof:
    proof = _Proof(way, {}, {})
    waiting = list(way.accounts)

    async def each() -> None:
        while waiting:
            account = waiting[0]
            try:
                if await host._verified(way.ctx, account, way.adapter, headers, body):
                    proof.signed[account.external_id] = account
            except CouldNotTell:
                proof.unread[account.external_id] = account
            waiting.pop(0)

    try:
        await asyncio.wait_for(each(), _VERIFY_WAIT_S)
    except TimeoutError:
        # What was not checked is as unknown as a secret that cannot be read.
        logger.warning("A network webhook's signature was not checked in time.")
        proof.late = True
        proof.unread.update((account.external_id, account) for account in waiting)
    return proof


def _live(account) -> bool:
    return account.status is not AccountStatus.DISCONNECTED


def _unnamed(item):
    return replace(item, handle="", display_name="")


def _say(proofs, item) -> None:
    """A message given to no account: what it withdraws is honoured by each that signed.

    A request to stop only takes away. No name or handle is copied to an account
    the person may never have met, and the words are read, never stored.
    """
    for proof in proofs:
        proof.said.extend(
            _unnamed(replace(item, external_account_id=each)) for each in proof.signed)


def _decide(host, proofs, received, lost: bool, shut: bool, dropped: set) -> bool:
    """Put each item on the accounts it is for. True when it must be sent again.

    *lost* says that an address could not be looked at, and *shut* that one is
    not open: either may hold the account a report that names none is for.
    """
    again = hidden = False
    total = sum(len(proof.signed) for proof in proofs)
    unread_any = lost or any(proof.unread for proof in proofs)
    for network, items in received.items():
        here = [proof for proof in proofs if proof.way.network == network]
        for position, item in enumerate(items):
            mark = (network, position)
            effect = host._effect(here[0].way.adapter, item)
            name = item.external_account_id
            if not name:
                # The platform named no account. What only takes away reaches
                # every account that signed. Anything else is the one that
                # signed at this address, and with more than one, in one
                # organisation or in several, it is never guessed.
                if effect in _EVERY_ACCOUNT:
                    again = again or unread_any
                    if effect is EventEffect.BLOCKS:
                        # No name is copied to an account the person may never have met.
                        item = _unnamed(item)
                    for proof in here:
                        proof.reports.extend(
                            (mark, replace(item, external_account_id=each))
                            for each in proof.signed)
                elif not unread_any and not shut and total == 1:
                    for proof in here:
                        proof.reports.extend(
                            (mark, replace(item, external_account_id=each))
                            for each in proof.signed)
                else:
                    if unread_any:
                        again = True
                        # It comes again. An edit applied now would withdraw the
                        # words that the retry is meant to store.
                        item = replace(item, edited_at=None)
                    else:
                        dropped.add(mark)
                        hidden = hidden or shut
                    if effect is None:
                        _say(here, item)
                continue
            found = [proof for proof in here if name in proof.signed]
            # An account whose secret could not be read is asked for again.
            unread = [proof.unread[name] for proof in here if name in proof.unread]
            if effect in _EVERY_ACCOUNT:
                again = again or bool(unread)
                chosen = found
            elif lost or any(_live(account) for account in unread):
                again = True
                if effect is None:
                    _say(found, replace(item, edited_at=None))
                continue
            else:
                holders = [proof for proof in found if _live(proof.signed[name])]
                if len(holders) > 1:
                    # Two organisations hold this account and one secret proves
                    # both: nothing says whose the message is.
                    dropped.add(mark)
                    logger.warning(
                        "Two organisations hold one platform account at a shared webhook "
                        "address, so its messages go to neither. Disconnect it in one.")
                    for proof in holders:
                        proof.said.append(_unnamed(item))
                    continue
                chosen = holders or found
            for proof in chosen:
                proof.reports.append((mark, item))
            if not found:
                # Any other name is nobody's here, and costs the others nothing.
                if unread:
                    again = True
                else:
                    dropped.add(mark)
    if hidden:
        logger.warning(
            "A report that names no account was given to nobody: one of the addresses "
            "served at a shared webhook URL is not open. Take out the key of one that "
            "was closed.")
    return again


async def _store(host, proof: _Proof, dropped: set, kept: set) -> tuple[int, int, bool]:
    """One organisation's items. How many were taken, how many not, and send again."""
    ctx, adapter = proof.way.ctx, proof.way.adapter
    again = False
    taken = short = 0
    groups: dict[str, list] = {}
    refused: dict[str, list] = {}
    for mark, item in proof.reports:
        account = proof.signed[item.external_account_id]
        try:
            host._check_item(account, adapter, item)
        except (PolicyRefused, ConfigError, RefusedBeforeEffect) as exc:
            if could_not_tell(exc):
                again = True
                kept.add(mark)
                continue
            if isinstance(exc, RefusedBeforeEffect) and exc.reason != "unregistered_interaction":
                raise
            dropped.add(mark)
            refused.setdefault(account.external_id, []).append(item)
            continue
        kept.add(mark)
        groups.setdefault(account.external_id, []).append(item)
    for item in proof.said:
        refused.setdefault(item.external_account_id, []).append(item)
    # First: messages that wait on a row never hold back a request to stop.
    for external_id, items in refused.items():
        try:
            await host._withdrawals(ctx, proof.signed[external_id], adapter, items)
        except Exception as exc:  # asked again, so that no opt-out is lost
            logger.warning("A refused item's withdrawal was not kept: %s", type(exc).__name__)
            again = True
    for external_id, items in groups.items():
        try:
            count = await host._take(ctx, proof.signed[external_id], adapter, tuple(items), True)
        except Exception as exc:  # one account never costs the others
            logger.warning("A webhook's items were not stored: %s", type(exc).__name__)
            again = True
            continue
        taken += count
        short += len(items) - count
    return taken, short, again


async def _hand_out(
    host, proofs: list[_Proof], headers, body: bytes, lost: bool, shut: bool = False,
) -> NetworkWebhookReply:
    # An organisation with no proof and a secret that could not be read is asked
    # for again, whatever the others took.
    again = lost or any(
        proof.late or (proof.unread and not proof.signed) for proof in proofs)
    proofs = [proof for proof in proofs if proof.signed or proof.unread]
    if not any(proof.signed for proof in proofs):
        if again:
            raise CouldNotTell("the webhook secret")
        return _REFUSED
    received: dict[str, tuple] = {}
    for proof in proofs:
        if proof.signed and proof.way.network not in received:
            received[proof.way.network] = tuple(
                await proof.way.adapter.receive(headers, body))
    dropped: set = set()
    kept: set = set()
    again = _decide(host, proofs, received, lost, shut, dropped) or again
    taken = short = 0
    took = None
    # Side by side, each in its own time. What is cut off is stored whole or not
    # at all, and comes again.
    stored = await asyncio.gather(*(
        asyncio.wait_for(_store(host, proof, dropped, kept), _STORE_WAIT_S)
        for proof in proofs
    ), return_exceptions=True)
    for proof, result in zip(proofs, stored):
        if isinstance(result, Exception):  # one organisation never costs the others
            logger.warning("A network webhook was not handled: %s", type(result).__name__)
            again = True
            continue
        if isinstance(result, BaseException):
            raise result
        count, missed, later = result
        taken += count
        short += missed
        again = again or later
        if count and took is None:
            took = proof.way
    # One that any account kept was not dropped.
    lost_items = len(dropped - kept) + short
    if lost_items:
        logger.warning("%d webhook items were dropped.", lost_items)
    reply = NetworkWebhookReply(
        status=503 if again else 200, body=b"try again" if again else b"",
        taken=taken, dropped=lost_items,
    )
    if again:
        return reply
    way = took or next(proof.way for proof in proofs if proof.signed)
    make = None if took is None else getattr(way.adapter, "answer_delivery", None)
    made = None if make is None else await make(headers, body)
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
