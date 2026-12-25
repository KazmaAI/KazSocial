"""One intake loop for every network, and one place that settles an unknown send.

Polling calls ``fetch_new`` with the stored cursor. A webhook calls
``verify_webhook`` and then ``receive``. The tenant is the one on ``ctx``,
already routed from the account. Stream is declared and stays unwired: it
raises NotWired and opens nothing. A request path only stores and wakes: the
worker hands the stored work to the flows (``runtime.services.worker``).
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import nullcontext
from dataclasses import replace
from datetime import datetime, timezone

from kazsocial.kernel.errors import (
    ConfigError, ConsentWithdrawn, CredentialsRefused, KillSwitchEngaged, NotWired, PolicyRefused,
    QuotaExceeded, RefusedBeforeEffect,
)
from kazsocial.kernel.ids import new_id
from kazsocial.kernel.registry import RegistryKind, require
from kazsocial.modules.runtime.ports import NetworkWebhookReply
from kazsocial.modules.runtime.services import deletions, webhooks
from kazsocial.modules.security.ports import (
    SecretRef, SecretRefId, SecretValue, TokenScheme, keys_as, keys_in_use, signing_keys,
)
from kazsocial.modules.storage.ports import CouldNotTell, could_not_tell, tenant_active
from kazsocial.modules.conversations.ports import (
    ConnectedAccountId, Conversation, ConversationId, DraftState, EventEffect, IntakeCursor,
    IntakeReceive,
    Interaction, InteractionId, NetworkId, NetworkPerson, NetworkPersonId, PlatformEvent,
    SealedReplyToken, Visibility, reply_token_aad, verifying_with,
    require_open,
)

_STREAM = "intake"

#: The refusal the flows give when the person's opt-out could not be read.
_COULD_NOT_TELL = "conversations.person.unreadable"

#: One unit hands on at most this many items, or works at most this long, then yields.
UNIT_MAX_ITEMS = 10
UNIT_BUDGET_S = 5.0

#: How often one unsettled send is asked about before a person must look.
RECONCILE_ATTEMPTS = 8
#: The longest one question to a platform may take.
RECONCILE_TIMEOUT_S = 30.0

#: The longest one scheduled clearing, or one network's content limit, may take.
CLEARING_TIMEOUT_S = 30.0

#: The longest one item may run before its claim goes back with a retry. It is
#: longer than a real send takes: a model call, then a network call whose own
#: timeout is far shorter. A caller may set it, up to the maximum.
ITEM_DEADLINE_S = 300.0
ITEM_DEADLINE_MAX_S = 3600.0

logger = logging.getLogger(__name__)

#: The events honoured even while the account or the module is switched off.
_HONOURED = (
    EventEffect.DELETES, EventEffect.DELETES_PERSON, EventEffect.BLOCKS,
    EventEffect.DELIVERY_FAILED,
)

#: What a suspended organisation still takes of events: what a person withdraws.
#: Requests to stop and edits that withdraw words are honoured beside these.
_WHILE_SUSPENDED = (EventEffect.DELETES, EventEffect.DELETES_PERSON, EventEffect.BLOCKS)


def keeps_work(exc: BaseException) -> bool:
    """A failure that is not the message's own: its work stays, and no attempt is counted.

    A used-up limit is one: the reply waits until there is room, or for a person.
    """
    return could_not_tell(exc) or isinstance(exc, QuotaExceeded)


class _Closed(Exception):
    """The work's account or module closed after its claim: the work is kept."""


#: Ends of the process after which a message is no longer run.
CUT_OFF_LIMIT = 3


class Host:
    """Routes an account to its network adapter and stores what that adapter reports."""

    def __init__(
        self, registry, conversations, flows, effects=None, clock=None, wake=None,
        item_deadline_s: float | None = None, routes=None, webhook_url: str | None = None,
    ) -> None:
        self._registry = registry
        self._conversations = conversations
        self._flows = flows
        #: ``(ctx, interaction)``, set by the composition: what is done with a
        #: message before the agent sees it.
        self.before_agent = None
        self._effects = effects
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._wake = wake
        #: The tenant routes, which a network's webhook address needs.
        self._routes = routes
        #: The public address of a network webhook, with ``{key}``, for a
        #: platform that signs it. ``webhook``, which gets no key, has none.
        self._webhook_url = webhook_url
        self.item_deadline_s = (
            ITEM_DEADLINE_S if item_deadline_s is None or not item_deadline_s > 0
            else min(float(item_deadline_s), ITEM_DEADLINE_MAX_S)
        )

    async def poll(self, ctx, account_id, *, database=None) -> int:
        """Read new interactions for one account. How many were handed to flows.

        Nothing is handed here: the batch is stored, the worker is woken, and
        this returns 0. *database* is held around the reads and the writes, and
        never while the platform is asked. The adapter's own transactions take
        it too when the caller limits them (``storage.ports.connections_limited``).
        """
        held = nullcontext() if database is None else database
        async with held:
            account = await self._conversations.get_account(ctx, account_id)
            # A withdrawal note closes the account before the row is updated.
            if getattr(account, "closed", False):
                return 0
            mode = self._guard(str(account.network))
            if not await self._operational(ctx, account):
                return 0
            if mode != "polling":
                return 0
            adapter = self._registry.network(str(account.network))
            previous = await self._conversations.intake_cursor(ctx, account.id, _STREAM)
        cursor = None if previous is None else previous.cursor
        try:
            fetched = await adapter.fetch_new(ctx, account.id, cursor)
        except CredentialsRefused as exc:
            # Not a failure to try again later: nothing is asked until a new sign-in.
            async with held:
                await self.sign_in_needed(ctx, account, exc)
            return 0
        async with held:
            # Removed or disabled while the fetch was awaited, or not.
            operational = await self._operational(
                ctx, await self._conversations.get_account(ctx, account.id), delivery=True,
            )
            await self._take(
                ctx, account, adapter, fetched.interactions, operational,
                polled=(fetched.cursor, previous),
            )
        return 0

    async def take_delivered(self, ctx, account, items) -> None:
        """Store the items of a delivery whose signature the caller already checked.

        For a platform that signs for a whole app, so no account's secret can
        verify it. A fault raises, and the route asks for the delivery again.
        """
        operational = await self._operational(ctx, account, delivery=True)
        adapter = self._registry.network(str(account.network))
        await self._take(ctx, account, adapter, tuple(items), operational)

    async def webhook(self, ctx, account_id, headers, body: bytes) -> int:
        """Verify a webhook, parse it, and store it. A bad signature stores nothing.

        When it cannot tell, such as a database fault, it raises: the route
        answers with a retryable error, so the platform delivers it again.
        """
        account = await self._conversations.get_account(ctx, account_id)
        mode = self._guard(str(account.network))
        if mode != "webhook":
            raise PolicyRefused(
                "This network does not receive webhooks. هذه الشبكة لا تستقبل خطافات.",
                policy_id="runtime.intake",
            )
        operational = await self._operational(ctx, account, delivery=True)
        adapter = self._registry.network(str(account.network))
        if not await self._verified(ctx, account, adapter, headers, body):
            return 0
        # One account's secret verified this: an item that names none is its own.
        received = tuple(
            item if item.external_account_id
            else replace(item, external_account_id=account.external_id)
            for item in await adapter.receive(headers, body)
        )
        await self._take(ctx, account, adapter, received, operational)
        return 0

    async def open_webhook(self, ctx, account_id) -> str:
        """A new webhook address for this account. The key is returned once, here.

        Only its digest is stored. An address the account had before, and no
        other account uses, is closed.
        """
        return await webhooks.open_address(self, ctx, account_id)

    async def join_webhook(self, ctx, account_id, key: str) -> None:
        """Serve another account of the same platform from an address already open."""
        await webhooks.join_address(self, ctx, account_id, key)

    async def close_webhook(self, ctx, account_id) -> bool:
        """Stop serving this account from its address. False when it had none."""
        return await webhooks.close_address(self, ctx, account_id)

    async def receive_webhook(
        self, key: str, method: str, query, headers, body: bytes,
    ) -> NetworkWebhookReply:
        """Take a raw webhook from any web framework and say what to answer.

        The key routes to the organisation, and the accounts of that address
        name the platform: one address serves one organisation and one platform,
        with any number of that organisation's accounts of it. A GET or an empty
        body is the platform's challenge, answered through ``accept_challenge``.
        A delivery is verified with each account's own secret, then each item
        goes to the account it names.
        """
        return await webhooks.receive(self, key, method, query, headers, body)

    async def ask_deletions(self, ctx, *, after: str = "") -> str:
        """Ask the platforms that tell deletions only when asked (``runtime.deletions``)."""
        def adapter_of(network: str):
            try:
                return self._registry.network(network)
            except ConfigError:
                return None

        async def usable(account) -> bool:
            return await self._operational(ctx, account)

        async def refused(account, exc) -> None:
            await self.sign_in_needed(ctx, account, exc)

        return await deletions.ask_deletions(
            ctx, self._conversations, adapter_of, usable=usable, refused=refused,
            clock=self._clock, after=after)

    async def erase_person(self, ctx, account_id, external_user_id: str) -> None:
        """Erase what this account holds of a person, by the platform's user id.

        The same as a report that the person's account was deleted on the
        platform, for an operator who was asked to do it by hand.
        """
        if not isinstance(external_user_id, str) or not external_user_id.strip():
            raise PolicyRefused(
                "Name the person to erase. سمِّ الشخص المطلوب محوه.",
                policy_id="runtime.intake",
            )
        account = await self._conversations.get_account(ctx, account_id)
        await self._conversations.apply_events(ctx, account.id, (PlatformEvent(
            effect=EventEffect.DELETES_PERSON, external_id="", occurred_at=self._clock(),
            external_user_id=external_user_id,
        ),))

    async def erase_account(self, ctx, account_id) -> int:
        """Erase what this account's people wrote and who they are.

        Messages, drafts, private text, names, handles, waiting replies and
        cards, as for each person reported deleted. A request to stop is kept.
        For an operator; an adapter raising ``ConsentWithdrawn`` does it by
        itself. Safe to repeat. How many people and messages were erased.
        """
        account = await self._conversations.get_account(ctx, account_id)
        return await self._conversations.erase_account(ctx, account.id)

    async def erase_due(self, ctx) -> int:
        """Finish an erasing that was cut short. The worker does this on its schedule."""
        return await self._conversations.erase_due(ctx)

    async def apply_content_limits(self, ctx) -> int:
        """Clear what is older than its platform allows. How many messages.

        Whether or not the account or the module is switched on. Each network has
        its own time, and one that fails or hangs does not stop the next: what it
        cleared stays cleared, and the failure is raised at the end.
        """
        limits = getattr(self._registry, "content_limits", None)
        total = 0
        failed = None
        for network, age in (limits() if limits is not None else {}).items():
            try:
                total += await asyncio.wait_for(
                    self._conversations.clear_content_older_than(ctx, network, age),
                    CLEARING_TIMEOUT_S,
                )
            except Exception as exc:  # a timeout included
                logger.warning("A network's content limit was not applied: %s", type(exc).__name__)
                failed = exc
        if failed is not None:
            raise failed
        return total

    async def _take(
        self, ctx, account, adapter, received, operational: bool, *, polled=None,
    ) -> tuple[int, str]:
        """Store one account's items, pushed or polled.

        How many were taken, and what kept the rest out when nothing was taken
        in (:meth:`_operational`). *polled* is a poll's ``(cursor, previous)``; a
        webhook has none.
        """
        why: list[str] = []
        if operational and polled is None:
            # Read again: removed or disabled while the webhook was awaited.
            operational = await self._operational(
                ctx, await self._conversations.get_account(ctx, account.id), delivery=True,
                why=why,
            )
        if operational:
            # No name is kept of somebody this account only saw.
            seen = tuple(
                replace(item, handle="", display_name="")
                for item in received if item.withdrawals_only)
            if seen:
                # Before the rest is stored, so that no cursor passes a request to stop.
                await self._forget(ctx, account, adapter, seen)
                received = tuple(item for item in received if not item.withdrawals_only)
                if not received and polled is None:
                    return len(seen), ""
            if polled is None:
                via = IntakeReceive.WEBHOOK
                previous = await self._conversations.intake_cursor(ctx, account.id, _STREAM)
                messages = [item for item in received if self._effect(adapter, item) is None]
                last = messages[-1].external_id if messages else (
                    None if previous is None else previous.cursor
                )
            else:
                via, (last, previous) = IntakeReceive.POLLING, polled
                if self._registry.intake(str(account.network)) == "stream":
                    via = IntakeReceive.STREAM
            try:
                refused = await self._keep(ctx, account, received, last, via, previous)
                return len(seen) + len(received) - refused, ""
            except PolicyRefused:
                # The write rechecks under the account's lock: a disable that
                # committed after the check above refuses it there. It still
                # refuses, after the withdrawals are honoured.
                if not await self._operational(
                    ctx, await self._conversations.get_account(ctx, account.id), delivery=True,
                ):
                    await self._forget(ctx, account, adapter, received)
                raise
        # Nothing is taken in and no cursor moves, but a withdrawal is still
        # honoured: a webhook is told the delivery arrived, so it is not sent
        # again, and a poll may not run before a waiting reply does.
        applied = await self._forget(ctx, account, adapter, received)
        # A webhook's answer counts what storage applied, requests to stop and
        # withdrawn words included. A poll counts its events, as before.
        if polled is None:
            return applied, "".join(why)
        return sum(self._effect(adapter, item) in _HONOURED for item in received), ""

    async def _verified(self, ctx, account, adapter, headers, body: bytes) -> bool:
        """The network's check, against this account's secret when it stores one.

        Each value the vault accepts is tried in turn, newest first. A network
        that declares ``WEBHOOK_KEYS`` has the platform's key set read for it
        first, and once more when the proof does not hold: keys change.
        """
        scheme = getattr(adapter, "WEBHOOK_KEYS", None)
        if isinstance(scheme, TokenScheme) and not keys_in_use():
            for again in (False, True):
                try:
                    document = await signing_keys(
                        ctx, adapter.config.get("http"), scheme, again=again)
                except Exception as exc:  # not read is not a forged delivery
                    raise CouldNotTell("the platform's keys") from exc
                with keys_as(document):
                    if await self._verified(ctx, account, adapter, headers, body):
                        return True
            return False
        if account.webhook_secret_ref is None:
            return await adapter.verify_webhook(headers, body)
        for secret in await self._webhook_secrets(ctx, account.webhook_secret_ref, adapter):
            with verifying_with(secret):
                if await adapter.verify_webhook(headers, body) is True:
                    return True
        return False

    async def _webhook_secrets(self, ctx, secret_ref, adapter) -> tuple[str, ...]:
        """Read now, and kept by nobody: a rotation needs no restart.

        A secret that cannot be read is not a forged delivery. It raises, so
        the platform is asked to deliver again.
        """
        vault = getattr(adapter, "config", {}).get("secrets")
        try:
            ref = SecretRef(SecretRefId(secret_ref))
            accepted = getattr(vault, "resolve_accepted", None)
            values = (
                await accepted(ctx, ref) if accepted is not None
                else (await vault.resolve(ctx, ref),)
            )
            found = tuple(value.reveal() for value in values if value.reveal())
        except Exception as exc:
            raise CouldNotTell("the webhook secret") from exc
        if not found:
            raise CouldNotTell("the webhook secret")
        return found

    async def settle(self, ctx, network_id: str, account_id, effect_id):
        """Ask the network that owns this effect, then record that answer. Not a retry.

        The account and the network are read from the stored effect. Another
        account, another network, or a result that names another effect writes
        nothing. A finished effect is not asked again.
        """
        if self._effects is None:
            raise ConfigError("The effect journal is not configured. سجل الإجراءات غير مهيأ.")
        stored = await self._effects.get(ctx, effect_id)
        if stored is None:
            raise ConfigError("The effect is not stored. الإجراء غير مسجّل.")
        if str(stored.target) != str(account_id):
            raise PolicyRefused(
                "This effect belongs to another account. هذا الإجراء يخص حسابا آخر.",
                policy_id="effects.reconcile",
            )
        account = await self._conversations.get_account(ctx, account_id)
        require_open(account)
        if str(account.network) != str(network_id):
            raise PolicyRefused(
                "This effect belongs to another network. هذا الإجراء يخص شبكة أخرى.",
                policy_id="effects.reconcile",
            )
        try:
            self._registry.binding(str(account.network), str(stored.kind))
        except (AttributeError, KeyError, ConfigError, NotWired, PolicyRefused):
            # A card effect is a channel's, though it carries the account id.
            raise PolicyRefused(
                "This effect belongs to another adapter. هذا الإجراء يخص محولا آخر.",
                policy_id="effects.reconcile",
            ) from None
        from kazsocial.modules.effects.ports import EffectStatus, delivery_is_stale

        if stored.status not in (
            EffectStatus.PENDING, EffectStatus.RUNNING, EffectStatus.UNKNOWN,
        ):
            return stored
        if (
            stored.status in (EffectStatus.PENDING, EffectStatus.RUNNING)
            and not delivery_is_stale(stored)
        ):
            raise PolicyRefused(
                "This effect is still running. Do not reconcile it yet. "
                "هذا الإجراء ما زال يعمل. لا تصالحه بعد.",
                policy_id="effects.reconcile",
            )
        adapter = self._registry.network(str(account.network))
        try:
            result = await adapter.reconcile(ctx, account.id, stored.id)
        except CredentialsRefused as exc:
            await self.sign_in_needed(ctx, account, exc)
            raise
        if getattr(result, "effect_id", None) != stored.id:
            raise PolicyRefused(
                "The check names another effect. الفحص يسمي إجراء آخر.",
                policy_id="effects.reconcile",
            )
        return await self._flows._apply_reconciliation(
            ctx, stored.id, account.id, str(account.network), result,
            checked_by=str(account.network),
        )

    async def reconcile_due(self, ctx) -> int:
        """Ask about every unsettled send that is due. How many were settled. Never sends.

        The lease counts the attempt and sets the longer wait before anything
        is asked. The ask runs outside any database transaction, with a time
        limit. After the last attempt a send still unsettled is left unknown
        and staff are told.
        """
        lease = getattr(self._flows, "_lease_reconciliations", None)
        if lease is None or self._effects is None:
            return 0
        from kazsocial.modules.effects.ports import EffectStatus

        open_states = (EffectStatus.PENDING, EffectStatus.RUNNING, EffectStatus.UNKNOWN)
        async def ask(row) -> bool:
            """One leased send. True when it is settled."""
            effect_id, account_id = row["effect_id"], row["account_id"]
            try:
                account = await self._conversations.get_account(ctx, account_id)
                if str(getattr(account, "status", "")) == "needs_reauth":
                    # Asked after the new sign-in: nothing was asked, so none is counted.
                    await self._flows._return_reconciliation(ctx, effect_id)
                    return False
                if getattr(account, "closed", False):
                    # Nothing is asked through a closed connection: a person looks.
                    await self._flows._give_up_reconciling(
                        ctx, effect_id, account.id, str(account.network),
                    )
                    return False
                if row["attempts"] <= RECONCILE_ATTEMPTS:
                    try:
                        await asyncio.wait_for(
                            self.settle(ctx, str(account.network), account.id, effect_id),
                            RECONCILE_TIMEOUT_S,
                        )
                    except ConsentWithdrawn:
                        pass  # counted: nothing will ever answer, so it ends
                    except CredentialsRefused:
                        await self._flows._return_reconciliation(ctx, effect_id)
                        return False
                    except Exception as exc:  # not wired, down or slow: no answer
                        logger.warning("A send could not be reconciled: %s", type(exc).__name__)
                stored = await self._effects.get(ctx, effect_id)
                if stored is None or stored.status not in open_states:
                    return True
                if row["attempts"] >= RECONCILE_ATTEMPTS:
                    await self._flows._give_up_reconciling(
                        ctx, effect_id, account.id, str(account.network),
                    )
            except Exception as exc:  # one send never stops the rest
                logger.warning("A reconciliation failed: %s", type(exc).__name__)
            return False

        # At once: each attempt is counted already, so a platform that does not
        # answer one send must not keep the others from being asked.
        return sum(await asyncio.gather(*(ask(row) for row in await lease(ctx))))

    async def organisation_active(self, ctx) -> bool:
        """False when the organisation is suspended. A failed read raises.

        A store with no database has no organisation status to read.
        """
        database = self._database()
        return True if database is None else await tenant_active(database, ctx)

    def _database(self):
        config = getattr(self._conversations, "config", None)
        return config.get("database") if isinstance(config, dict) else None

    async def sign_in_needed(
        self, ctx, account, refused: CredentialsRefused | None = None,
    ) -> None:
        """The platform refused the credentials *account* was read with.

        Call it too around an adapter call of your own that raises
        ``CredentialsRefused``, with the account as read before the call. Pass
        what was raised: ``ConsentWithdrawn`` also erases the account's people.
        """
        if await self._conversations.require_sign_in(
            ctx, account.id, account.connected_at,
            withdrawn=isinstance(refused, ConsentWithdrawn),
        ):
            logger.warning("Account %s needs signing in again.", account.id)

    async def _operational(
        self, ctx, account, *, delivery: bool = False, why: list[str] | None = None,
    ) -> bool:
        """The organisation is active, the account connected, its module and option on.

        *why* gets ``account`` or ``organisation`` when that is what stops it.
        A missing row is off. ``kept_floors`` does not keep intake running.
        With *delivery*, an account that needs signing in counts as connected:
        what a platform delivers is stored, and waits.
        """
        from kazsocial.modules.conversations.ports import AccountStatus
        from kazsocial.modules.profiles.ports import module_of, operation_open

        status = getattr(account, "status", None)
        if status is not AccountStatus.CONNECTED and not (
            delivery and status is AccountStatus.NEEDS_REAUTH
        ):
            if why is not None:
                why.append("account")
            return False
        conversations = self._conversations
        database = self._database()
        network_id = str(account.network)
        module_id = module_of(getattr(conversations, "registries", None), network_id)
        if database is None or module_id is None:
            return False
        if not await tenant_active(database, ctx):
            if why is not None:
                why.append("organisation")
            return False
        return await operation_open(database, ctx, module_id, network_id)

    def _guard(self, network_id: str) -> str:
        mode = self._registry.intake(network_id)
        return mode

    def _check_names(self, account, item) -> None:
        """One report names this account and this account's network.

        A report for another account is refused, not skipped, so a batch that
        disagrees with itself is not half stored.
        """
        if item.external_account_id != account.external_id:
            raise PolicyRefused(
                "This interaction names another account. هذا التفاعل يخص حسابا آخر.",
                policy_id="runtime.intake",
            )
        if str(item.network) != str(account.network):
            raise PolicyRefused(
                "This interaction names another network. هذا التفاعل يخص شبكة أخرى.",
                policy_id="runtime.intake",
            )

    def _check_received(self, account, item) -> None:
        """A message also has a registered kind of this network and a visibility.

        The visibility must be the port's own type: a plain string would store
        private text as public.
        """
        self._check_names(account, item)
        if not isinstance(item.visibility, Visibility):
            raise PolicyRefused(
                "This interaction has no valid visibility. هذا التفاعل بلا ظهور صالح.",
                policy_id="runtime.intake",
            )
        require(
            getattr(self._conversations, "registries", None),
            RegistryKind.INTERACTION_KINDS, item.kind,
            message="That interaction kind is not registered. نوع التفاعل غير مسجل.",
            reason="unregistered_interaction",
        )
        registries = getattr(self._conversations, "registries", None)
        owner = next(
            (entry.module for entry in getattr(registries, "entries", ())
             if entry.kind is RegistryKind.INTERACTION_KINDS and entry.id == item.kind),
            None,
        )
        from kazsocial.modules.profiles.ports import module_of

        network_module = module_of(registries, str(account.network))
        if owner is not None and owner not in ("conversations", network_module):
            raise PolicyRefused(
                "This interaction kind belongs to another network. "
                "نوع التفاعل يخص شبكة أخرى.",
                policy_id="runtime.intake",
            )

    def _check_item(self, account, adapter, item) -> None:
        """One report, checked as intake checks it: a message or a declared event."""
        if self._effect(adapter, item) is None:
            self._check_received(account, item)
        else:
            self._check_names(account, item)

    @staticmethod
    def _effect(adapter, item) -> EventEffect | None:
        """What the network declared this report's kind does, or None for a message."""
        return getattr(adapter, "EVENT_EFFECTS", {}).get(item.kind)

    def _split(self, account, adapter, received) -> tuple[list, list]:
        """The messages, and the declared events. Every report names this account."""
        messages, events = [], []
        for item in received:
            effect = self._effect(adapter, item)
            if effect is None:
                self._check_received(account, item)
                messages.append(item)
                continue
            self._check_names(account, item)
            events.append(self._event(effect, item))
        unblocking = getattr(adapter, "UNBLOCKING_KINDS", frozenset())
        events.extend(
            self._event(EventEffect.UNBLOCKS, item)
            for item in messages if item.kind in unblocking
        )
        return messages, events

    @staticmethod
    def _event(effect: EventEffect, item) -> PlatformEvent:
        return PlatformEvent(
            effect=effect, external_id=item.external_id, occurred_at=item.occurred_at,
            external_user_id=item.external_user_id, handle=item.handle,
            display_name=item.display_name,
            detail=item.text if effect is EventEffect.DELIVERY_FAILED else "",
        )

    async def _forget(self, ctx, account, adapter, received) -> int:
        """What is honoured of a delivery that is otherwise not taken in. How many.

        Deletions, blocks, failed sends, the opt-out words of this account's
        private messages, and that a message of this account was edited. A
        suspended organisation takes only what people withdraw: not the report
        that a send failed.
        """
        honoured = _HONOURED
        database = self._database()
        if (
            database is not None
            and any(self._effect(adapter, item) is EventEffect.DELIVERY_FAILED
                    for item in received)
            and not await tenant_active(database, ctx)
        ):
            honoured = _WHILE_SUSPENDED
        kept, said = [], []
        for item in received:
            effect = self._effect(adapter, item)
            if effect in honoured:
                self._check_names(account, item)
                kept.append(self._event(effect, item))
            elif (
                effect is None
                and item.external_account_id == account.external_id
                and str(item.network) == str(account.network)
            ):
                said.append(item)
        applied = 0
        if said:
            applied = await self._conversations.honour_reports(
                ctx, account.id, tuple(said)) or 0
        if kept:
            await self._conversations.apply_events(ctx, account.id, tuple(kept))
        return applied + len(kept)

    async def _withdrawals(self, ctx, account, adapter, refused) -> None:
        """What is honoured of this account's items that were refused.

        A refusal of a report never costs a person their opt-out or a deletion.
        """
        await self._forget(ctx, account, adapter, tuple(
            item for item in refused
            if item.external_account_id == account.external_id
            and str(item.network) == str(account.network)
        ))

    async def _keep(self, ctx, account, received, cursor, via: IntakeReceive, previous) -> int:
        now = self._clock()
        adapter = self._registry.network(str(account.network))
        try:
            received, events = self._split(account, adapter, received)
        except (PolicyRefused, RefusedBeforeEffect):
            # Still refused whole: nothing of it is stored.
            await self._withdrawals(ctx, account, adapter, received)
            raise
        people: list[NetworkPerson] = []
        conversations: list[Conversation] = []
        stored = []
        edit_ids: dict[InteractionId, str] = {}
        for item in received:
            person_id = NetworkPersonId(new_id())
            people.append(NetworkPerson(
                id=person_id, account_id=account.id,
                network=NetworkId(str(account.network)), external_user_id=item.external_user_id,
                handle=item.handle or item.external_user_id, first_seen=item.occurred_at,
                last_seen=item.occurred_at, display_name=item.display_name, language=item.language,
                suspected_bot=item.automated,
            ))
            conversation_id = None
            if item.conversation_external_id:
                conversation_id = ConversationId(new_id())
                conversations.append(Conversation(
                    id=conversation_id, account_id=ConnectedAccountId(account.id),
                    network=NetworkId(str(account.network)),
                    external_id=str(item.conversation_external_id), visibility=item.visibility,
                    started_at=item.occurred_at, last_activity_at=item.occurred_at,
                    reply_window_ends_at=item.reply_window_ends_at,
                ))
            stored.append(Interaction(
                id=InteractionId(new_id()), account_id=ConnectedAccountId(account.id),
                network=NetworkId(str(account.network)), kind=item.kind, external_id=item.external_id,
                visibility=item.visibility, occurred_at=item.occurred_at, received_at=now,
                person_id=person_id, conversation_id=conversation_id, text=item.text,
                language=item.language, in_reply_to_external_id=item.in_reply_to_external_id,
                edited_at=item.edited_at, unreadable=item.unreadable,
                has_attachment=item.has_attachment,
            ))
            if item.edited_at is not None and item.edit_external_id:
                edit_ids[stored[-1].id] = item.edit_external_id
        tokens = await self._sealed_tokens(ctx, adapter, zip(received, stored))
        cursor_id = new_id() if previous is None else previous.id
        batch = await self._conversations.advance_intake(ctx, IntakeCursor(
            id=cursor_id, account_id=account.id, stream=_STREAM, receive_via=via,
            cursor=cursor, last_polled_at=now,
        ), tuple(stored), people=tuple(people), conversations=tuple(conversations),
            **({"events": tuple(events)} if events else {}),
            **({"reply_tokens": tokens} if tokens else {}),
            **({"edit_ids": edit_ids} if edit_ids else {}))
        if self._wake is not None:
            self._wake(ctx, account.id)
        refused = getattr(batch, "refused", 0)
        if refused:
            logger.warning("%d items disagreed with their thread's visibility.", refused)
        return refused

    async def _sealed_tokens(self, ctx, adapter, pairs) -> tuple:
        """Seal each reply token before it reaches storage. None is stored in clear.

        A token that cannot be sealed is dropped, and the message is still
        taken in: the send then finds none and uses the platform's other way.
        A read that failed raises, so the platform's report is read again.
        """
        vault = getattr(adapter, "config", {}).get("secrets")
        found = []
        for report, interaction in pairs:
            value, ends = report.reply_token, report.reply_token_expires_at
            if not value or not isinstance(ends, datetime):
                continue
            token_id = new_id()
            try:
                sealed = await vault.seal_value(
                    ctx, SecretValue(str(value)), aad=reply_token_aad(ctx.tenant_id, token_id),
                )
            except Exception as exc:
                if could_not_tell(exc):
                    raise
                logger.warning("A reply token was not kept: %s", type(exc).__name__)
                continue
            found.append(SealedReplyToken(token_id, interaction.id, ends, sealed))
        return tuple(found)

    async def account_open(self, ctx, account_id) -> bool:
        """The account is connected and its module and option are on, read again now."""
        account = await self._conversations.get_account(ctx, account_id)
        return await self._operational(ctx, account)

    async def due_accounts(self, ctx) -> tuple:
        """Accounts with stored work that is due now, or a claim whose lease ended."""
        due = getattr(self._conversations, "due_intake_accounts", None)
        if due is None:
            return ()
        return await due(ctx)

    async def claim_polls(
        self, ctx, intervals, lease_s: float, limit: int,
    ) -> tuple[tuple, float | None]:
        """This organisation's accounts due for a poll, claimed, and when the next is due.

        *intervals* is each polled network's seconds between polls, and *limit*
        the most accounts to claim. Each claim is
        ``(account_id, network, token, failures)``.
        """
        claim = getattr(self._conversations, "claim_due_polls", None)
        if claim is None:
            return (), None
        return await claim(ctx, intervals, lease_s, limit)

    async def finish_poll(self, ctx, account_id, token, delay_s: float, failed: bool) -> None:
        """Give a poll's claim back and set when the account is read next."""
        await self._conversations.finish_poll(ctx, account_id, token, delay_s, failed)

    async def next_work_at(self, ctx):
        """When the earliest stored work of any store is due, or None.

        Each store is asked through its owner: the intake work through
        conversations, and the completions, cards and approval expiries
        through flows.
        """
        moments = []
        upcoming = getattr(self._conversations, "next_intake_work_at", None)
        if upcoming is not None:
            moments.append(await upcoming(ctx))
        resume = getattr(self._flows, "_next_resume_at", None)
        if resume is not None:
            moments.append(await resume(ctx))
        return min((moment for moment in moments if moment is not None), default=None)

    async def drain(
        self, ctx, account_id, *, lease_s: float = 60.0,
        max_items: int = UNIT_MAX_ITEMS, budget_s: float | None = UNIT_BUDGET_S,
    ) -> int:
        """Hand pending work on, one bounded unit at a time. A failure does not skip the rest.

        Each claim carries a token and a lease. The lease is renewed while the
        item runs; when the renewal fails the item is cancelled before it can
        take another step, and this drain touches the row no more. Only its
        holder finishes or gives it back; a failure gives it back for a later,
        increasing retry, and the stop switch keeps it without counting an
        attempt. At most *max_items* items are handled, or *budget_s* of work,
        then the unit yields so one organisation cannot hold the pass.

        An item that runs past ``item_deadline_s`` is cancelled and its claim
        goes back with a retry. Cancelling sends nothing again: an effect that
        had started stays running or unknown in the journal, under the same
        key, so the next attempt asks about it and does not repeat it.
        """
        handed = 0
        handled = 0
        skipped: set = set()
        started = self._clock()
        while handled < max_items:
            if budget_s is not None and (self._clock() - started).total_seconds() >= budget_s:
                break
            # A suspended organisation's work is not claimed: it stays stored.
            if not await self.organisation_active(ctx):
                break
            claim = await self._conversations.claim_intake_work(
                ctx, account_id, tuple(skipped), lease_s=lease_s,
            )
            if claim is None:
                return handed
            handled += 1
            interaction_id = claim.interaction_id
            if claim.cut_off >= CUT_OFF_LIMIT:
                # It ended the process each time: a person takes it, and it is not run again.
                try:
                    await self._flows._hand_to_person(ctx, interaction_id)
                except Exception as exc:  # the claim stays, and is counted again
                    logger.warning("A message was not handed to a person: %s", type(exc).__name__)
                    skipped.add(interaction_id)
                    continue
                await self._conversations.finish_intake_work(ctx, claim)
                continue
            lost = asyncio.Event()
            hand = asyncio.create_task(self._hand(ctx, interaction_id))
            renewal = asyncio.create_task(self._renew(ctx, claim, lease_s, lost))
            try:
                await asyncio.wait(
                    {hand, renewal}, timeout=self.item_deadline_s,
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if not hand.done():
                    # The lease is another worker's now, or the deadline passed:
                    # stop before another step.
                    late = not renewal.done()
                    await self._settle(hand)
                    if not late:
                        skipped.add(interaction_id)
                        continue
                    if hand.cancelled():
                        await self._give_back(ctx, claim, error="TimeoutError")
                        skipped.add(interaction_id)
                        continue
                ran = hand.result()
            except PolicyRefused as exc:
                await self._settle(hand)
                if exc.policy_id == _COULD_NOT_TELL:
                    # Not a refusal for good: the person could not be read.
                    await self._give_back(ctx, claim, error=type(exc).__name__, keep=True)
                    skipped.add(interaction_id)
                    continue
                await self._conversations.finish_intake_work(ctx, claim)
                continue
            except _Closed:
                await self._settle(hand)
                await self._give_back(ctx, claim, retry=False)
                break
            except KillSwitchEngaged:
                await self._settle(hand)
                await self._give_back(ctx, claim, retry=False)
                raise
            except asyncio.CancelledError:
                # Stop: the item is stopped and waited for before its claim is
                # given back, so nothing drafts or sends after another worker
                # may hold it. The same order on every exit.
                await self._settle(hand)
                await self._give_back(ctx, claim)
                raise
            except Exception as exc:
                await self._settle(hand)
                await self._give_back(
                    ctx, claim, error=type(exc).__name__, keep=keeps_work(exc),
                    not_before=getattr(exc, "not_before", None),
                )
                skipped.add(interaction_id)
                continue
            finally:
                renewal.cancel()
                await asyncio.gather(renewal, return_exceptions=True)
            if lost.is_set():
                skipped.add(interaction_id)
                continue
            if not await self._conversations.finish_intake_work(ctx, claim):
                # The token no longer held: the other worker owns the outcome.
                skipped.add(interaction_id)
                continue
            if ran:
                handed += 1
        return handed

    async def _renew(self, ctx, claim, lease_s: float, lost: asyncio.Event) -> None:
        """Keep the claim's lease alive while its item runs. Sets *lost* when it cannot."""
        interval = max(lease_s / 3.0, 0.05)
        while True:
            await asyncio.sleep(interval)
            try:
                held = await self._conversations.renew_intake_work(
                    ctx, claim, lease_s=lease_s,
                )
            except Exception:
                held = False
            if not held:
                lost.set()
                return

    async def _settle(self, hand: asyncio.Task) -> None:
        """Stop the item and wait for it. Its claim is never touched while it runs."""
        if not hand.done():
            hand.cancel()
        await asyncio.gather(hand, return_exceptions=True)

    async def _give_back(
        self, ctx, claim, *, retry: bool = True, error: str = "", keep: bool = False,
        not_before=None,
    ) -> None:
        """Release a claim this drain still owns. A token that no longer holds is no error."""
        kept = {"keep": True} if keep else {}
        if keep and not_before is not None:
            kept["not_before"] = not_before
        await self._conversations.release_intake_work(
            ctx, claim, retry=retry, error=error, **kept,
        )

    async def _hand(self, ctx, interaction_id) -> bool:
        """True when this pass handed the interaction to a flow."""
        item = await self._conversations.get_interaction(ctx, interaction_id)
        if getattr(item, "deleted_on_network_at", None) is not None:
            return False
        # The state is read again here, not only when the work was claimed: a
        # removal that committed meanwhile wins over this hand.
        if not await self.account_open(ctx, item.account_id):
            # Suspended since the claim: the work is kept, not finished.
            if not await self.organisation_active(ctx):
                raise KillSwitchEngaged("suspended")
            # Switched off or signed out, perhaps for a while: not finished.
            raise _Closed
        if self.before_agent is not None:
            # Consent and requests about a person's data are read first, also from
            # a person the agent never answers. A fault leaves the work for later.
            await self.before_agent(ctx, item)
        lookup = getattr(self._flows, "_runs_for_interaction", None)
        if lookup is not None:
            runs = await lookup(ctx, interaction_id)
            if runs and getattr(item, "revision", 0):
                # Edited since: only a run for the words as they are now stops
                # another. ``run`` itself refuses a second reply.
                runs = [
                    run for run in runs if run.draft_id is not None and (
                        await self._conversations.get_draft(ctx, run.draft_id)
                    ).state is not DraftState.DISCARDED
                ]
            if runs:
                return False
        if item.person_id is not None:
            person = await self._conversations.get_person(ctx, item.person_id)
            if person.restricted or "never_reply" in person.tags or (
                getattr(person, "blocked_us", False)
            ):
                return False
        await self._flows.run(ctx, item.id)
        return True
