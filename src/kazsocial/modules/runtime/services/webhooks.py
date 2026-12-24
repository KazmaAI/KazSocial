"""The way in for a network's webhook: one address, one call, any web framework.

An address is a secret path. Its key is made once and only its digest is kept,
on the accounts it serves and in the tenant routes, which name the organisation
before anything else is known. One address may serve several accounts of one
organisation on one platform, because a platform may put several of them in one
body. Each item goes to the account it names, and only to an account whose own
secret signed the body.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import itertools
import logging
import secrets
from collections.abc import Mapping
from dataclasses import replace
from uuid import UUID

from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.webhooks import BodyChallenge, DeliveryAnswer, address_of
from kazsocial.modules.conversations.ports import EventEffect, answering_with, verifying_with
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


async def receive_shared(
    host, keys, method: str, query: Mapping[str, str],
    headers: Mapping[str, str], body: bytes,
) -> NetworkWebhookReply:
    """One request for every address served at one URL, and one combined answer."""
    replies = []
    for key in dict.fromkeys(keys):
        reply = await receive(host, key, method, query, headers, body, shared=True)
        if reply.challenge and reply.status == 200:
            return reply
        replies.append(reply)
    taken = sum(reply.taken for reply in replies)
    # Every organisation read the same items: what none of them took was dropped.
    dropped = max(0, max((r.taken + r.dropped for r in replies), default=0) - taken)
    ok = [reply for reply in replies if reply.status == 200]
    if any(reply.status == 503 for reply in replies):
        return replace(_AGAIN, taken=taken, dropped=dropped)
    if not ok:
        return _REFUSED
    if dropped:
        logger.warning("%d webhook items were dropped.", dropped)
    # The one that took something may have made an answer for this request.
    best = next((reply for reply in ok if reply.taken), ok[0])
    return replace(best, taken=taken, dropped=dropped)


async def receive(
    host, key: str, method: str, query: Mapping[str, str],
    headers: Mapping[str, str], body: bytes, *, shared: bool = False,
) -> NetworkWebhookReply:
    """Never raises for a delivery: what could not be done is answered 503."""
    try:
        return await _receive(host, key, method, query, headers, body, shared)
    except Exception as exc:
        logger.warning("A network webhook was not handled: %s", type(exc).__name__)
        return _AGAIN


def _lowered(headers: Mapping[str, str]) -> dict[str, str] | None:
    """Header names in lower case, or None when two names differ only in case."""
    found = {str(name).lower(): value for name, value in headers.items()}
    return found if len(found) == len(headers) else None


async def _receive(host, key, method, query, headers, body, shared) -> NetworkWebhookReply:
    if not isinstance(key, str) or not key:
        return _REFUSED
    digest = _digest(key)
    tenant_id = await _routes(host).resolve(RouteKind.NETWORK_WEBHOOK, digest.hex())
    if tenant_id is None:
        return _REFUSED
    ctx = Context(
        tenant_id=tenant_id, actor=Actor(ActorKind.SYSTEM, new_id()), trace_id="network-webhook",
    )
    accounts = await host._conversations.accounts_at_webhook(ctx, digest)
    if not accounts:
        return _REFUSED
    network = str(accounts[0].network)
    accounts = tuple(item for item in accounts if str(item.network) == network)
    if host._guard(network) != "webhook":
        return _REFUSED
    adapter = host._registry.network(network)
    challenge = getattr(adapter, "WEBHOOK_CHALLENGE", None)
    answer = getattr(adapter, "WEBHOOK_ANSWER", None)
    if not isinstance(challenge, BodyChallenge | None) or not isinstance(
        answer, DeliveryAnswer | None,
    ):
        logger.warning("A network declares a webhook need the core does not know.")
        return _REFUSED
    with addressed_as(address_of(host._webhook_url, key)):
        if str(method).upper() in ("GET", "HEAD") or not body:
            return await _challenge(host, ctx, adapter, accounts, query)
        headers = _lowered(headers)
        if headers is None:
            return _REFUSED
        fields = None if challenge is None else challenge.read(body, headers)
        if fields is not None:
            return await _body_challenge(
                host, ctx, adapter, accounts, headers, body, challenge, fields)
        reply = await _deliver(host, ctx, adapter, accounts, headers, body, shared)
    # Headers on a delivery's reply are an answer the network made for it.
    if answer is None or reply.status != 200 or reply.headers:
        return reply
    return replace(
        reply, body=answer.words.encode(), headers={"content-type": answer.content_type})


async def _body_challenge(
    host, ctx, adapter, accounts, headers, body, challenge, fields,
) -> NetworkWebhookReply:
    """Answered only for an open account, after the platform's proof was verified.

    The proof is the body's signature, or the account's own token in the body.
    """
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


async def _deliver(
    host, ctx, adapter, accounts, headers, body, shared: bool,
) -> NetworkWebhookReply:
    signed: dict[str, object] = {}
    unread: set[str] = set()
    for account in accounts:
        try:
            if await host._verified(ctx, account, adapter, headers, body):
                signed[account.external_id] = account
        except CouldNotTell:
            unread.add(account.external_id)
    if not signed:
        if unread:
            raise CouldNotTell("the webhook secret")
        return _REFUSED
    again = False
    taken = dropped = 0
    groups: dict[str, list] = {}
    refused: dict[str, list] = {}
    received = await adapter.receive(headers, body)
    reports = []
    for item in received:
        if item.external_account_id:
            reports.append(item)
            continue
        # The platform named no account. What only takes away reaches every
        # account that signed. Anything else is the one that signed, and with
        # more than one it is never guessed.
        effect = host._effect(adapter, item)
        if effect in _EVERY_ACCOUNT:
            again = again or bool(unread)
            if effect is EventEffect.BLOCKS:
                # No name is copied to an account the person may never have met.
                item = replace(item, handle="", display_name="")
            reports.extend(replace(item, external_account_id=name) for name in signed)
        elif unread:
            again = True
        elif len(signed) != 1:
            dropped += 1
        else:
            reports.append(replace(item, external_account_id=next(iter(signed))))
    for item in reports:
        account = signed.get(item.external_account_id)
        if account is None:
            # An account whose secret could not be read is asked for again. Any
            # other name is nobody's here, and costs the others nothing.
            if item.external_account_id in unread:
                again = True
            else:
                dropped += 1
            continue
        try:
            host._check_item(account, adapter, item)
        except (PolicyRefused, ConfigError, RefusedBeforeEffect) as exc:
            if could_not_tell(exc):
                again = True
                continue
            if isinstance(exc, RefusedBeforeEffect) and exc.reason != "unregistered_interaction":
                raise
            dropped += 1
            refused.setdefault(account.external_id, []).append(item)
            continue
        groups.setdefault(account.external_id, []).append(item)
    for external_id, items in groups.items():
        try:
            count = await host._take(ctx, signed[external_id], adapter, tuple(items), True)
        except Exception as exc:  # one account never costs the others
            logger.warning("A webhook's items were not stored: %s", type(exc).__name__)
            again = True
            continue
        taken += count
        dropped += len(items) - count
    for external_id, items in refused.items():
        try:
            await host._withdrawals(ctx, signed[external_id], adapter, items)
        except Exception as exc:  # asked again, so that no opt-out is lost
            logger.warning("A refused item's withdrawal was not kept: %s", type(exc).__name__)
            again = True
    if dropped and not shared:
        logger.warning("%d webhook items were dropped.", dropped)
    reply = NetworkWebhookReply(
        status=503 if again else 200, body=b"try again" if again else b"",
        taken=taken, dropped=dropped,
    )
    make = getattr(adapter, "answer_delivery", None)
    if again or not taken or make is None:
        return reply
    made = await make(headers, body)
    if made is None:
        return reply
    if (
        not isinstance(made, DeliveryAnswer) or len(made.words) > _MAX_ANSWER
        or _names_someone(made.words, received)
    ):
        logger.warning("A network's answer to a delivery was not given out.")
        return reply
    return replace(
        reply, body=made.words.encode(), headers={"content-type": made.content_type})
