"""Approval cards on a chat channel. The token stays in the vault."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from uuid import UUID

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import (
    ConfigError, KillSwitchEngaged, NotWired, PolicyRefused, RefusedBeforeEffect,
)
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import new_id
from kazsocial.modules.effects.ports import EffectIntent, refusal_is_retryable
from kazsocial.modules.storage.ports import tenant_active
from kazsocial.modules.security.ports import parse_secret_uri
from kazsocial.modules.channels.adapters.store_postgres import (
    CONNECTION_COLUMNS,
    PostgresChannelLinks,
    connection_from_row,
)
from kazsocial.modules.channels.ports import (
    Button, Capability, ChannelConnection, ChatType, MessageKind, OutgoingCard, RefusedByApp,
    OutgoingMessage,
)
from kazsocial.modules.conversations.ports import ProposedAction, utf16_units
from kazsocial.modules.governor.ports import CARD_CLEANUP

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CardDelivery:
    """One eligible reviewer's card and what the journal says became of it.

    ``outcome`` is the stored effect outcome: done (sent), unknown (may have
    been sent: never resent), or refused (not sent: the caller may retry it
    under the same key). None means no card was attempted.
    """

    link_id: UUID
    member_id: UUID
    outcome: Outcome | None
    detail: str = ""
    #: True when a refusal provably never reached the chat app, so one more attempt may claim it.
    retryable: bool = False


def card_effect_key(request_id, link_id) -> str:
    """One journal key for one approval request and one member link."""
    return f"channel.card:{request_id}:{link_id}"


#: A link code is what ``issue_code`` makes: eight lowercase hex characters.
_LINK_CODE = re.compile(r"[0-9a-f]{8}")

#: The card's words: title, approve, reject, and the text that does what they do.
_CARD_WORDS: dict[Locale, tuple[str, str, str, str]] = {
    Locale.EN: (
        "Approve the reply", "Approve", "Reject",
        'Reply "approve {card}" or "reject {card}".',
    ),
    Locale.AR: (
        "اعتمد الرد", "موافقة", "رفض",
        'أجب "موافقة {card}" أو "رفض {card}".',
    ),
}

#: The words a text decision may start with, in both languages.
_DECISION_WORDS = {
    "approve": "approve", "موافقة": "approve", "reject": "reject", "رفض": "reject",
}


def can_reply(capabilities) -> bool:
    """Whether a member can press a button here and then send words back."""
    return Capability.BUTTONS in capabilities and bool(
        capabilities & {Capability.WEBHOOKS, Capability.SOCKET, Capability.LONG_POLLING},
    )


def card_words(
    version, locale, writer: str = "", *, new_post: bool = False, delete: bool = False,
) -> str:
    """The draft's words, that they are a new public post when they are, who
    wrote them when a member did, and why the agent asked for a person."""
    arabic_card = locale == Locale.AR
    if not version.needs_person:
        notes = []
        if delete:
            notes.append("حذف هذا المنشور" if arabic_card else "Delete this post")
        if new_post:
            notes.append("منشور عام جديد" if arabic_card else "A new public post")
        if writer:
            notes.append(f"{'بقلم' if arabic_card else 'Written by'} {writer}")
        return version.text + ("\n\n" + "\n".join(notes) if notes else "")
    english, _, arabic = version.person_reason.partition(" | ")
    reason = arabic if arabic_card else english
    lead = "يطلب الوكيل أن تقرأ هذا" if arabic_card else "The agent asks you to read this"
    return f"{version.text}\n\n⚠ {lead}: {reason}" if reason else f"{version.text}\n\n⚠ {lead}."


def approval_card(
    text: str, card_id, locale: Locale = Locale.EN, *, buttons: bool = True, edit: bool = False,
):
    """The card for one draft, in the connection's language.

    A chat app without buttons gets the text commands instead, so the card is
    still decidable.
    """
    title, approve, reject, fallback = _CARD_WORDS.get(locale, _CARD_WORDS[Locale.EN])
    return OutgoingCard(
        title=title,
        body=text,
        locale=locale,
        buttons=(
            (
                Button(label=approve, payload=f"approve:{card_id}"),
                Button(label=reject, payload=f"reject:{card_id}"),
                *((Button(
                    label="تعديل" if locale == Locale.AR else "Edit", payload=f"edit:{card_id}",
                ),) if edit else ()),
            )
            if buttons
            else ()
        ),
        text_fallback=fallback.format(card=card_id),
    )


#: How long the desk waits for the new words after a press on Edit.
EDIT_MINUTES = 10

_EDIT_ASK = (
    f"Send the new text as your next message, within {EDIT_MINUTES} minutes. "
    f"أرسل النص الجديد في رسالتك التالية خلال {EDIT_MINUTES} دقائق."
)
_EDIT_MAY_NOT = "You may not edit this draft. لا يحق لك تعديل هذه المسودة."
_EDIT_GONE = (
    "The draft changed or the card closed, so your text was not used. "
    "تغيرت المسودة أو أغلقت البطاقة، فلم يُستخدم نصك."
)
_EDIT_SAVED = (
    "Saved as a new version. It still needs approval. "
    "حُفظ نسخة جديدة، وما زال يحتاج إلى اعتماد."
)
_CARD_APPROVED = "This request was approved. This card is closed. اعتُمد هذا الطلب. أُغلقت هذه البطاقة."
_CARD_REJECTED = "This request was rejected. This card is closed. رُفض هذا الطلب. أُغلقت هذه البطاقة."
_CARD_DECIDED = "Your decision is recorded. This card is closed. سُجّل قرارك. أُغلقت هذه البطاقة."
_CARD_CLOSED = "This request is closed. This card is closed. أُغلق هذا الطلب وهذه البطاقة."
_CARD_PASSED = (
    "This request was passed to the next person. This card is closed. "
    "أُحيل هذا الطلب إلى الشخص التالي. أُغلقت هذه البطاقة."
)


def closing_words(status: str) -> str:
    """What an earlier card says once the request has moved or closed."""
    return {
        "approved": _CARD_APPROVED,
        "rejected": _CARD_REJECTED,
        "superseded": _EDIT_REPLACED,
        "pending": _CARD_DECIDED,
        "passed_on": _CARD_PASSED,
    }.get(status, _CARD_CLOSED)
#: Open cards of one connection whose request was closed, or whose member
#: decided on the web. Parameters: the organisation and the connection.
_CARDS_TO_CLOSE = (
    "from channel_approval_cards c "
    "join channel_links l on l.tenant_id = c.tenant_id and l.id = c.link_id "
    "join channel_messages m on m.tenant_id = c.tenant_id "
    "and m.approval_request_id = c.approval_request_id and m.member_id = c.member_id "
    "and m.kind = 'card' and m.direction = 'outbound' and m.external_message_id is not null "
    "where c.tenant_id = %s and l.connection_id = %s and c.closed_shown_at is null "
    "and c.status in ('pending', 'void') "
    "and kazsocial_request_closing(c.tenant_id, c.approval_request_id, c.member_id) is not null "
    # A clean-up already replaces this card once. A second edit would say
    # the same thing again.
    "and not exists (select 1 from channel_card_cleanups k "
    "where k.tenant_id = m.tenant_id and k.message_id = m.id)"
)
_EDIT_REPLACED = (
    "This draft was edited. This card is closed. "
    "عُدّلت هذه المسودة. أُغلقت هذه البطاقة."
)


_HELP = (
    "/link CODE: link this chat with the code from your account page. /help: this list.\n"
    "/link CODE: اربط هذه المحادثة بالرمز من صفحة حسابك. /help: هذه القائمة."
)


def decision_command(text: str) -> tuple[str, str] | None:
    """``(action, card id)`` when a text message decides a card, in either language."""
    words = (text or "").strip().split()
    if len(words) != 2:
        return None
    action = _DECISION_WORDS.get(words[0].lower())
    if action is None:
        return None
    try:
        return action, str(UUID(words[1]))
    except ValueError:
        return None


def channel_capabilities(kind: str, registries=None, option_id: str = "") -> frozenset:
    """What the chat app supports: its module's declaration first, then the built-in map.

    A channel package declares its capabilities in its own ``kinds.py``
    (``CHANNEL_CAPABILITIES``). The central mapping answers only for a kind
    that declares none, so a new app never edits a central file.
    """
    from kazsocial.kernel.registry import Registries, RegistryKind
    from kazsocial.modules.channels.ports import CAPABILITIES, ChannelKind
    from kazsocial.modules.profiles.ports import module_of

    if isinstance(registries, Registries) and option_id:
        owner = module_of(registries, option_id)
        if owner is not None:
            declared = frozenset(
                entry.value.capability
                for entry in registries.entries
                if entry.kind is RegistryKind.CHANNEL_CAPABILITIES
                and entry.module == owner
                and getattr(entry.value, "capability", None) is not None
            )
            if declared:
                return declared
    name = str(kind).rsplit(".", 1)[-1]
    try:
        return CAPABILITIES.get(ChannelKind(name), frozenset())
    except ValueError:
        return frozenset()


def _locale(value) -> Locale:
    try:
        return Locale(value)
    except ValueError:
        return Locale.EN


def link_code(message) -> str | None:
    """The one linking code a message carries, from its text or its command."""
    words = (message.text or "").strip().split()
    if getattr(message, "command", None):
        words = [str(message.command), *(str(arg) for arg in message.args)]
    if not words:
        return None
    # In a group a command may name the bot ("/link@the_bot"). The code is
    # still read there, so that it is burned.
    if words[0].lower().lstrip("/").split("@", 1)[0] == "link":
        words = words[1:]
    if len(words) != 1 or _LINK_CODE.fullmatch(words[0].strip().lower()) is None:
        return None
    return words[0].strip().lower()


def is_link_request(message) -> bool:
    """Whether a message asks to link: a code, or a link command with a code."""
    return link_code(message) is not None


#: A press that is not counted. Fixed words: nothing of the database's.
_NOT_ACTIVE = (
    "Your decision was not counted: your membership is not active. "
    "لم يُحتسب قرارك: عضويتك غير نشطة."
)
_MAY_NOT_DECIDE = (
    "Your decision was not counted: you may not decide this request now. "
    "لم يُحتسب قرارك: لا يمكنك البت في هذا الطلب الآن."
)


#: What a presser is told when the press was counted, or changed nothing.
_COUNTED = "Your decision was recorded. سُجّل قرارك."
_NOT_OPEN = (
    "Your decision was not counted: this card is not open for you. "
    "لم يُحتسب قرارك: هذه البطاقة غير مفتوحة لك."
)
_EXPIRED = (
    "Your decision was not counted: this card has expired. "
    "لم يُحتسب قرارك: انتهت صلاحية هذه البطاقة."
)
_ALREADY = (
    "Your decision was not counted: you already decided this request. "
    "لم يُحتسب قرارك: سبق أن بتتّ في هذا الطلب."
)
#: What a presser is told about their own card that already holds a decision.
_RECORDED = {
    "accepted": "Your approval is already recorded. موافقتك مسجّلة من قبل.",
    "rejected": "Your rejection is already recorded. رفضك مسجّل من قبل.",
}
#: The longest one answer to a press may take. Chat apps wait a few seconds.
_ACK_DEADLINE_S = 2.5
#: A thread's name may be seen by others in the chat: fixed words only.
_THREAD_TITLE = "Approval · اعتماد"
#: Marks a sent card whose message row could not be written, to write it later.
_NOTE_OWED = "Sent; its record is still to be written. أُرسلت وسجلها لم يُكتب بعد."
#: The waits before each try to record a sent card.
_NOTE_TRIES_S = (0.0, 0.2, 1.0)


def _require_text(version) -> None:
    """A draft erased with its source has no text: no request and no card for it."""
    if not str(version.text).strip():
        raise PolicyRefused(
            "The source of this draft was erased. مُحي مصدر هذه المسودة.",
            policy_id="approval.source_erased",
        )


#: What replaces a card whose words are gone, by language.
_GONE_CARD = {
    Locale.EN: (
        "Approval card",
        "The message this card was about was changed or removed. Its words are no longer here.",
    ),
    Locale.AR: (
        "بطاقة اعتماد",
        "الرسالة التي كانت هذه البطاقة عنها عُدّلت أو أُزيلت. لم يعد كلامها هنا.",
    ),
}
#: The longest one replacing call to a chat app may take.
_CLEANUP_DEADLINE_S = 30.0
#: A card still not replaced after this long is left, and staff are told.
_CLEANUP_GIVES_UP = "7 days"


def _inside(message) -> dict[str, str]:
    """The thread a message was written in, to answer there."""
    thread = getattr(message, "thread_ref", None)
    return {"thread": thread} if thread else {}


def gone_card(locale: Locale = Locale.EN) -> OutgoingCard:
    """The card that says the message is gone: no words of it, no draft, no button."""
    title, body = _GONE_CARD.get(locale, _GONE_CARD[Locale.EN])
    return OutgoingCard(title=title, body=body, locale=locale)


class ApprovalDesk:
    """Links a member with a one-time code, sends a card, and accepts it."""

    def __init__(
        self, database, channel, opener, executed, links=None, adapters=None, registries=None,
        effects=None, wake=None, revise=None, limit=None, length=None,
    ) -> None:
        self._database = database
        self._channel = channel
        self._opener = opener
        self._executed = executed
        self._bound: ChannelConnection | None = None
        self._adapters = adapters
        self._registries = registries
        self._effects = effects
        self._given_links = links
        self._store = links if links is not None else PostgresChannelLinks({"database": database})
        self._wake = wake
        self._cards_changed = None
        #: ``(ctx, draft_id, expected_version, text, member_id)``: the new
        #: version's number, or None when the draft has moved on. No reviser, no editing.
        self._revise = revise
        #: ``(ctx, draft_id)``: the longest text the draft's network takes, or None.
        self._limit = limit
        #: ``(ctx, draft_id, text)``: that length in the network's own units.
        #: None keeps the UTF-16 count.
        self._length = length

    @property
    def connection(self) -> ChannelConnection | None:
        return self._bound

    @connection.setter
    def connection(self, value: ChannelConnection | None) -> None:
        """One desk serves one connection. A different one is refused, never swapped."""
        if (
            self._bound is not None and value is not None
            and str(value.id) != str(self._bound.id)
        ):
            raise ConfigError(
                "The desk is bound to another connection. المكتب مرتبط بقناة أخرى.",
            )
        self._bound = value

    def _issue_store(self, connection: ChannelConnection) -> PostgresChannelLinks:
        """The store that issues a code: the injected one, or one that can read the module's setting.

        The channel adapter carries its own module-scoped settings reader, so the
        declared link-code lifetime reaches the store. A store built here without
        one keeps the store's upper bound when the module declares no setting.
        """
        if self._given_links is not None:
            return self._given_links
        channel = (
            self._adapters.channel(str(connection.adapter))
            if self._adapters is not None
            else self._channel
        )
        settings = getattr(channel, "config", {}).get("settings")
        return PostgresChannelLinks({
            "database": self._database,
            "registries": self._registries,
            "settings": settings,
        })

    async def issue_code(self, ctx: Context, member_id) -> str:
        """Return a code once. The row keeps only its hash."""
        return (await self.issue_link(ctx, member_id)).code

    async def issue_link(self, ctx: Context, member_id):
        """The same code with when it ends."""
        await self._require_open(ctx)
        if not await tenant_active(self._database, ctx):
            raise PolicyRefused(
                "The organisation is suspended. الجهة موقوفة.", policy_id="tenancy.suspended",
            )
        connection = self._connection()
        issued = await self._issue_store(connection).issue_code(
            ctx, member_id, connection.kind, connection.id,
        )
        return issued

    async def handshake(self, headers, query, body):
        """The platform's challenge answer from this connection's adapter, or None."""
        connection = self._connection()
        return await self._adapter(connection).handshake(headers, query, body)

    def delivery_answer(self):
        """The words this connection's app expects when a delivery was taken, or None."""
        return getattr(self._adapter(self._connection()), "WEBHOOK_ANSWER", None)

    async def verified(self, ctx: Context, headers, body: bytes) -> bool:
        """Whether the channel is open and the chat app signed this body. A failed read raises."""
        if not await self._open(ctx):
            return False
        connection = self._connection()
        channel = self._adapter(connection)
        secret = await self._webhook_secret(ctx, connection, channel)
        return await channel.verify_webhook(headers, body, secret) is True

    async def receive(self, ctx: Context, headers, body: bytes) -> bool:
        """A verified webhook links a code or decides a card.

        True when the webhook verified, False when it was refused (a closed
        channel or a bad signature). A bad secret changes nothing, and a
        failed read raises.
        """
        if not await self.verified(ctx, headers, body):
            return False
        channel = self._adapter(self._connection())
        return await self.take(ctx, await channel.parse_webhook(headers, body))

    async def take(self, ctx: Context, messages) -> bool:
        """Act on parsed messages of a verified delivery or an open connection.

        False when a suspended organisation was asked to do something.
        """
        connection = self._connection()
        for message in messages:
            # A command may carry no text, so neither question needs any.
            asks = (
                message.kind is MessageKind.BUTTON_PRESS
                or decision_command(message.text) is not None
                or is_link_request(message)
            )
            if asks and not await tenant_active(self._database, ctx):
                # A suspended organisation accepts no press, decision or link.
                return False
            # A refusal is the answer to one message. It never stops the
            # others, and never makes the chat app send the delivery again.
            # A database fault raises, so that it is sent again.
            if message.kind is MessageKind.BUTTON_PRESS:
                try:
                    told = await self._press(ctx, connection, message)
                except PolicyRefused as refused:
                    logger.info("A button press was refused: %s", refused.policy_id)
                    told = str(refused.safe_message)
                await self._acknowledge(ctx, connection, message.callback_ref, told)
            elif message.text or getattr(message, "command", None):
                try:
                    decision = decision_command(message.text)
                    if decision is not None:
                        await self._decide(ctx, connection, message.sender_id, *decision)
                    elif getattr(message, "command", None) == "help":
                        await self.help(ctx, message)
                    elif is_link_request(message):
                        await self._link(ctx, connection, message)
                    else:
                        await self._take_edit(ctx, connection, message)
                except PolicyRefused as refused:
                    logger.info("A chat message was refused: %s", refused.policy_id)
        if self._wake is not None:
            self._wake(ctx)
        return True

    async def open_request(
        self, ctx: Context, interaction, draft, version, proposed=None, policy_id=None,
    ):
        """Open (or reuse) the request for this exact proposal. Returns its id.

        The stop switch is asked before the request is opened. The proposal is
        the original one: action, account, subject, draft, version and digest.
        Nothing here names an action of its own.
        """
        if self.connection is not None:  # without one, the web queue holds the request
            await self._require_open(ctx)
        _require_text(version)
        if self._effects is None:
            raise ConfigError("The approval card has no journal. بطاقة الاعتماد بلا سجل.")
        await self._require_clear(ctx, self._effects, interaction)
        return await self._request_id(
            ctx, interaction, draft, version, policy_id, proposed,
        )

    async def send_card(
        self, ctx: Context, interaction, request_id, draft, version,
    ) -> tuple[CardDelivery, ...]:
        """Send one journaled card per linked member. The stop switch is asked again.

        Returns one delivery per eligible reviewer. A card already sent comes
        back done and is not sent again; an unknown one is never resent; a
        refused one did not go out, and the caller retries it under the same
        request-and-link key.
        """
        if self._effects is None:
            raise ConfigError("The approval card has no journal. بطاقة الاعتماد بلا سجل.")
        _require_text(version)
        effects = self._effects
        delivered = []
        # Asked before and after the reviewers are chosen: while nobody may act,
        # "no reviewer" must not be recorded as every card sent.
        await self._require_clear(ctx, effects, interaction)
        for link in await self._links(ctx):
            if not await self._may_review(ctx, link.member_id, request_id):
                continue
            # A missing adapter is found before the journal claims a send.
            self._adapter(self._connection())
            await self._require_open(ctx)
            workspace_id = await self._require_clear(ctx, effects, interaction)
            result = await self._deliver_card(
                ctx, effects, interaction, request_id, link, draft, version, workspace_id,
            )
            retryable = False
            if result.outcome is Outcome.REFUSED:
                stored = await effects.get(ctx, result.effect_id)
                retryable = stored is not None and refusal_is_retryable(stored)
            delivered.append(CardDelivery(
                link.id, link.member_id, result.outcome, result.detail, retryable,
            ))
        await self._require_clear(ctx, effects, interaction)
        return tuple(delivered)

    async def open_card(
        self, ctx: Context, interaction, draft, version, proposed=None, policy_id=None,
    ) -> None:
        """One request, then one journaled card to each linked member.

        The journal key is the request and the link. An unknown outcome is not
        sent again. A caller that must store its waiting run first calls
        :meth:`open_request` and :meth:`send_card` around it.
        """
        request_id = await self.open_request(
            ctx, interaction, draft, version, proposed, policy_id,
        )
        await self.send_card(ctx, interaction, request_id, draft, version)

    async def mark_sent(self, ctx: Context, request_id) -> None:
        await self._executed(ctx, request_id)

    async def _webhook_secret(self, ctx: Context, connection, channel) -> str:
        """The webhook secret, through SecretStorePort.resolve. The store has no reveal.

        A reference that is absent, malformed or empty is a named refusal. A
        failed read raises: it is never read as "no secret".
        """
        ref = connection.secret_refs.get("webhook_secret", "")
        if not isinstance(ref, str) or not ref:
            raise ConfigError(
                "The connection has no webhook secret. الاتصال بلا سر خطاف ويب.",
            )
        vault = channel.config.get("secrets")
        if vault is None:
            raise ConfigError("No secret store is configured. لا متجر أسرار معدّا.")
        try:
            parsed = parse_secret_uri(ref)
        except ConfigError as exc:
            raise ConfigError(
                "The webhook secret is not a secret:// reference. "
                "سر خطاف الويب ليس مرجع secret://.",
            ) from exc
        value = await vault.resolve(ctx, parsed)
        plain = value.reveal()
        if not isinstance(plain, str) or not plain.strip():
            raise ConfigError("The webhook secret is empty. سر خطاف الويب فارغ.")
        return plain

    async def _require_open(self, ctx: Context) -> None:
        if not await self._open(ctx):
            raise PolicyRefused(
                "The channel is switched off. القناة متوقفة.", policy_id="channels.desk",
            )

    async def _open(self, ctx: Context) -> bool:
        """The connection is active and its module and option are on.

        A failed read raises: it is never answered as a closed channel.
        """
        from kazsocial.modules.profiles.ports import module_of, operation_open

        connection = self._connection()
        if connection.enabled is not True or self._database is None:
            return False

        async def read(session):
            return await session.fetch_value(
                "select status from channel_connections where id = %s", (connection.id,),
            )

        status = await self._database.transaction(ctx, read)
        if status != "active":
            return False
        option_id = str(connection.adapter)
        module_id = module_of(self._registries, option_id)
        if self._registries is None or module_id is None:
            return False
        return await operation_open(self._database, ctx, module_id, option_id)

    def _connection(self) -> ChannelConnection:
        if self.connection is None:
            raise RuntimeError("The channel is not connected.")
        return self.connection

    async def _require_clear(self, ctx, effects, interaction):
        """The stop switch, before a request is opened and before a card is sent.

        Returns the stored workspace of the account the card is about. The
        context's own workspace is not trusted for that: a worker's names none,
        or another one. A switch on any workspace the card touches stops it:
        the account's, the chat connection's and the context's. A read that
        did not happen stops it too.
        """
        account_id = getattr(interaction, "account_id", None)
        try:
            own, desk = await self._stored_workspaces(ctx, account_id)
            for workspace_id in dict.fromkeys(
                (own, desk, getattr(ctx, "workspace_id", None)),
            ):
                switch = await effects._kill_switches.engaged_for(
                    ctx, workspace_id=workspace_id, account_id=account_id,
                    action="channel.card", autonomous=True,
                )
                if switch is not None:
                    break
        except Exception as exc:
            raise KillSwitchEngaged("unknown") from exc
        if switch is not None:
            raise KillSwitchEngaged(str(getattr(switch, "scope", "tenant")))
        return own

    async def _stored_workspaces(self, ctx, account_id):
        """The workspaces of the account and of the chat connection, as stored."""
        connection = self.connection
        if self._database is None:
            # Nothing is stored to read, and such a desk is closed: see _open.
            return getattr(ctx, "workspace_id", None), None

        async def work(session):
            own = await session.fetch_value(
                "select kazsocial_account_workspace(%s, %s)", (ctx.tenant_id, account_id),
            )
            desk = None if connection is None else await session.fetch_value(
                "select workspace_id from channel_connections where id = %s",
                (connection.id,),
            )
            return own, desk

        own, desk = await self._database.transaction(ctx, work)
        if own is None:
            raise ConfigError("The account is not stored. الحساب غير مسجّل.")
        return own, desk

    async def _request_id(self, ctx, interaction, draft, version, policy_id=None, proposed=None):
        """The opener returns the open request for this draft version.

        ``policy_id`` is the flow's required policy. The opener refuses it when
        that policy does not cover this account. ``proposed`` is the original
        proposal; when it is absent the stored draft supplies its own action.
        """
        if self._opener is None:
            raise ConfigError("The approval card has no request. بطاقة الاعتماد بلا طلب.")
        if proposed is None:
            proposed = ProposedAction(
                action=getattr(draft, "action", ""), account_id=interaction.account_id,
                interaction_id=getattr(interaction, "interaction_id", interaction.id),
                person_id=interaction.person_id, text=version.text,
            )
        return await self._opener(ctx, proposed, draft.id, version.number, policy_id)

    # -- a card whose words are gone -----------------------------------------

    async def clear_cards(self, ctx: Context, *, limit: int = 20) -> int:
        """Replace the cards of this connection whose stored words are gone.

        Each attempt first stores when the next one is due, by the database's
        clock, so a worker that dies here loses nothing and two workers do not
        take one card together. A connection that is switched off leaves its
        cards waiting. The call only removes words, so no stop switch holds it
        back; a suspended organisation waits, as all its work does.
        """
        if self._effects is None or self._database is None:
            return 0
        connection = self._connection()
        await self._show_closed(ctx, connection, limit)

        async def claim(session):
            # A card that left while its row could not be written is written now,
            # from the journal, so that its words can be cleared like any other.
            # Words already gone are blanked by the table's own trigger, which
            # queues the card below.
            await session.execute(
                "insert into channel_messages (id, tenant_id, connection_id, direction, "
                "external_chat_id, external_message_id, member_id, kind, body, "
                "approval_request_id, effect_id, sent_at) "
                "select gen_random_uuid(), c.tenant_id, l.connection_id, 'outbound', "
                "coalesce(c.sent_chat_id, l.external_chat_id), e.external_id, l.member_id, 'card', "
                "kazsocial_draft_version_text(c.tenant_id, c.draft_id, c.draft_version), "
                "c.approval_request_id, e.id, e.finished_at "
                "from kazsocial_effects_noted(%s, 'channel.card', %s) e "
                "join channel_approval_cards c on "
                "e.idempotency_key = 'channel.card:' || c.approval_request_id::text "
                "|| ':' || c.link_id::text "
                "join channel_links l on l.tenant_id = c.tenant_id and l.id = c.link_id "
                "where c.tenant_id = %s and l.connection_id = %s "
                "and coalesce(c.sent_chat_id, l.external_chat_id) is not null and not exists ("
                "select 1 from channel_messages m where m.tenant_id = c.tenant_id "
                "and m.effect_id = e.id) on conflict do nothing",
                (ctx.tenant_id, _NOTE_OWED, ctx.tenant_id, connection.id),
            )
            return await session.fetch_all(
                "update channel_card_cleanups set attempts = attempts + 1, "
                "next_attempt_at = now() "
                "+ make_interval(secs => least(60 * power(2, attempts), 3600)) "
                "where tenant_id = %s and id in ("
                "select id from channel_card_cleanups "
                "where tenant_id = %s and connection_id = %s and finished_at is null "
                "and next_attempt_at <= now() order by next_attempt_at, id limit %s "
                "for update skip locked) "
                "returning id, attempts, external_chat_id, external_message_id, "
                "queued_at < now() - %s::interval as too_old",
                (ctx.tenant_id, ctx.tenant_id, connection.id, limit, _CLEANUP_GIVES_UP),
            )

        cards = await self._database.transaction(ctx, claim)
        if not cards or not await self._open(ctx):
            return 0
        cleared = 0
        for card in cards:
            try:
                cleared += int(await self._clear_card(ctx, connection, card))
            except Exception as exc:  # one card never keeps the next
                logger.warning(
                    "A staff card with removed words was not replaced: %s. "
                    "It is tried again.", type(exc).__name__,
                )
        return cleared

    async def _clear_card(self, ctx, connection, card) -> bool:
        """One card: replaced, or deleted where the app cannot edit."""
        capabilities = channel_capabilities(
            connection.kind, self._registries, str(connection.adapter),
        )
        ways = [
            way for way, needs in (("replaced", Capability.EDITS), ("deleted", Capability.DELETES))
            if needs in capabilities
        ]
        if not ways:
            await self._finish_cleanup(ctx, card["id"], "unreachable")
            return False
        done_as = {"way": "", "none_built": False}
        adapter = self._adapter(connection)
        chat, message = str(card["external_chat_id"]), str(card["external_message_id"])

        async def act(record):
            for way in ways:
                call = (
                    adapter.update_card(
                        ctx, connection, chat, message,
                        gone_card(_locale(connection.default_locale)),
                    ) if way == "replaced"
                    else adapter.delete_message(ctx, connection, chat, message)
                )
                try:
                    await asyncio.wait_for(call, _CLEANUP_DEADLINE_S)
                except NotWired:  # the app has not built this way: the next one
                    continue
                done_as["way"] = way
                return EffectResult(Outcome.DONE, record.id, message)
            done_as["none_built"] = True
            raise RefusedBeforeEffect(
                "This chat app cannot replace a card. لا يستطيع هذا التطبيق تبديل بطاقة.",
                reason="not_wired",
            )

        # A key for each attempt: the call writes the same fixed words, or
        # deletes, so doing it again after an unknown outcome adds nothing.
        intent = EffectIntent(
            kind=CARD_CLEANUP, target=str(connection.id),
            idempotency_key=f"card-cleanup:{card['id']}:{card['attempts']}",
            request_digest=hashlib.sha256(str(card["id"]).encode()).hexdigest(),
            summary="A card whose words are gone is replaced.",
            workspace_id=connection.workspace_id,
        )
        result = await self._effects.perform(ctx, intent, act, autonomous=True)
        if result.outcome is Outcome.DONE:
            await self._finish_cleanup(ctx, card["id"], done_as["way"])
            return True
        if done_as["none_built"]:
            await self._finish_cleanup(ctx, card["id"], "unreachable")
        elif card["too_old"]:
            await self._finish_cleanup(ctx, card["id"], "gave_up")
        return False

    async def _finish_cleanup(self, ctx, cleanup_id, outcome: str) -> None:
        """Record how a card's clean-up ended. One that left words is told to staff."""

        async def work(session):
            row = await session.fetch_one(
                "update channel_card_cleanups set finished_at = now(), outcome = %s "
                "where tenant_id = %s and id = %s and finished_at is null returning id",
                (outcome, ctx.tenant_id, cleanup_id),
            )
            if row is not None and outcome in ("unreachable", "gave_up"):
                await session.execute(
                    "select kazsocial_append_event(%s, %s, 'channel.card_not_cleared', "
                    "'card_cleanup', %s, %s::jsonb)",
                    (ctx.tenant_id, new_id(), str(cleanup_id), json.dumps({
                        "reason_en": "A staff card still holds words that were removed. "
                        "Delete it in the chat app.",
                        "reason_ar": "بطاقة موظفين ما زالت تحمل كلاما أُزيل. "
                        "احذفها في تطبيق المحادثة.",
                        "outcome": outcome,
                    })),
                )

        await self._database.transaction(ctx, work)
        if outcome in ("unreachable", "gave_up"):
            logger.warning(
                "A staff card with removed words could not be replaced (%s). "
                "Delete it in the chat app.", outcome,
            )

    async def next_card_cleanup_at(self, ctx: Context) -> datetime | None:
        """When this connection's next clean-up is due, or None."""
        if self._database is None:
            return None
        connection = self._connection()

        async def work(session):
            # ``least`` skips a null: with no card to close, the clean-up's own time.
            return await session.fetch_value(
                "select least((select min(next_attempt_at) from channel_card_cleanups "
                "where tenant_id = %s and connection_id = %s and finished_at is null), "
                "(select now() where %s and exists (select 1 " + _CARDS_TO_CLOSE + ")))",
                (ctx.tenant_id, connection.id, self._effects is not None,
                 ctx.tenant_id, connection.id),
            )

        return await self._database.transaction(ctx, work)

    async def _show_closed(self, ctx: Context, connection, limit: int) -> None:
        """Cards a decision or an edit taken elsewhere closed: each says so, once.

        The web writes only the database. This is how the chat hears of it.
        """
        async def read(session):
            return await session.fetch_all(
                "select c.id, kazsocial_request_closing(c.tenant_id, c.approval_request_id, "
                "c.member_id) as status, m.external_chat_id, m.external_message_id "
                + _CARDS_TO_CLOSE + " order by c.id limit %s",
                (ctx.tenant_id, connection.id, limit),
            )

        for card in await self._database.transaction(ctx, read):
            words = closing_words(card["status"])
            await self._close_card(ctx, connection, card, words)

            async def shown(session, card_id=card["id"]):
                await session.execute(
                    "update channel_approval_cards set closed_shown_at = now(), "
                    "status = case when status = 'pending' then 'void' else status end "
                    "where tenant_id = %s and id = %s",
                    (ctx.tenant_id, card_id),
                )

            await self._database.transaction(ctx, shown)

    async def _deliver_card(
        self, ctx, effects, interaction, request_id, link, draft, version, workspace_id,
    ):
        """Claim the request-and-link key, then send. A stored outcome is not sent."""
        text = version.text
        # Read before the journal claims the send: a failed read is tried again.
        writer = await self._writer(ctx, version)
        intent = EffectIntent(
            kind="channel.card", target=str(interaction.account_id),
            idempotency_key=card_effect_key(request_id, link.id),
            request_digest=hashlib.sha256(
                f"{request_id}:{link.id}:{version.number}:{text}".encode(),
            ).hexdigest(),
            summary="An approval card.",
            workspace_id=workspace_id,
        )

        async def act(record):
            # The stored card's id: a retry finds the row of the first try, and
            # its buttons must name that row.
            stored = await self._insert_card(
                ctx, request_id, link, draft.id, version.number, new_id(),
            )
            if stored is None:
                # Closed for good: nothing is sent and it is not tried again.
                return EffectResult(
                    Outcome.REFUSED, record.id,
                    detail="The card for this request is closed. بطاقة هذا الطلب مغلقة.",
                )
            card_id, expires_at = stored
            connection = self._connection()
            capabilities = channel_capabilities(
                connection.kind, self._registries, str(connection.adapter),
            )
            locale = _locale(connection.default_locale)
            card = replace(approval_card(
                card_words(
                    version, locale, writer,
                    new_post=getattr(interaction, "new_post", False),
                    delete=getattr(interaction, "deleting", False),
                ), card_id, locale,
                buttons=Capability.BUTTONS in capabilities,
                edit=(
                    self._revise is not None and can_reply(capabilities)
                    and not getattr(interaction, "deleting", False)
                ),
            ), expires_at=expires_at)
            chat = str(link.direct_chat_id)
            thread = await self._thread_of(
                ctx, connection, chat,
                await self._first_card(ctx, connection, chat, draft.id),
            )
            if thread is not None:
                card = replace(card, thread_ref=thread)
            try:
                sent = await self._adapter(connection).send_card(ctx, connection, chat, card)
            except RefusedByApp as exc:  # settled: it would be refused again
                return EffectResult(Outcome.REFUSED, record.id, detail=exc.safe_message)
            # The card is out: whatever happens to its row, the journal keeps its id.
            noted = await self._note_sent(
                ctx, link, sent.external_id, text, request_id, record.id,
            )
            return EffectResult(
                Outcome.DONE, record.id, sent.external_id, "" if noted else _NOTE_OWED,
            )

        return await effects.perform(ctx, intent, act, autonomous=True, retry_refused=True)

    async def _writer(self, ctx: Context, version) -> str:
        """The name of the member who wrote these words, on one line. Empty: the agent did."""
        member = getattr(version, "written_by", None)
        if member is None or getattr(version, "by_agent", False):
            return ""

        async def read(session):
            return await session.fetch_value(
                "select kazsocial_member_name(%s, %s)", (ctx.tenant_id, member),
            )

        return " ".join(str(await self._database.transaction(ctx, read) or "").split())[:80]

    async def _thread_of(
        self, ctx: Context, connection, chat: str, root: str | None, inside: str | None = None,
    ) -> str | None:
        """The thread one approval lives in, or None: then the message goes to the chat.

        *inside* is the thread the words were written in, *root* the first
        card. A thread only gathers messages, so no failure keeps one back.
        """
        app = self._adapter(connection)
        if getattr(app, "THREADS_UNDER_MESSAGES", False) is not True:
            return None
        if inside:
            return inside
        if not root:
            return None
        try:
            return await app.start_thread(
                ctx, connection, chat, root.split(",")[0], _THREAD_TITLE,
            ) or None
        except Exception as exc:
            logger.warning("A thread was not opened: %s", type(exc).__name__)
            return None

    async def _first_card(self, ctx: Context, connection, chat: str, draft_id) -> str | None:
        """The first card of this draft in this chat, where the app has threads."""
        app = self._adapter(connection)
        if getattr(app, "THREADS_UNDER_MESSAGES", False) is not True:
            return None

        async def work(session):
            return await session.fetch_value(
                "select m.external_message_id from channel_messages m "
                "join channel_approval_cards c on c.tenant_id = m.tenant_id "
                "and c.approval_request_id = m.approval_request_id "
                "and c.member_id = m.member_id "
                "where m.tenant_id = %s and m.connection_id = %s and m.external_chat_id = %s "
                "and m.kind = 'card' and m.direction = 'outbound' and c.draft_id = %s "
                "and m.external_message_id is not null order by m.sent_at, m.id limit 1",
                (ctx.tenant_id, connection.id, chat, draft_id),
            )

        try:
            return await self._database.transaction(ctx, work)
        except Exception as exc:  # a message outside the thread is still the message
            logger.warning("The first card was not found: %s", type(exc).__name__)
            return None

    def _adapter(self, connection: ChannelConnection):
        """The connection's own chat app. One injected adapter is the step 9 path."""
        if self._adapters is not None:
            return self._adapters.channel(str(connection.adapter))
        if self._channel is None:
            raise ConfigError("No channel adapter is configured. لا محول قناة.")
        return self._channel

    async def may_send(self, ctx: Context) -> bool:
        """The organisation is active and this connection, its module and option are on."""
        return await tenant_active(self._database, ctx) and await self._open(ctx)

    async def help(self, ctx: Context, message) -> None:
        """What can be typed to the bot, in both languages, once for each message."""
        if self._effects is None or not await self.may_send(ctx):
            return
        connection = self._connection()
        await self._say(
            ctx, connection, str(message.chat_id), _HELP,
            f"help:{connection.id}:{message.external_id}", **_inside(message),
        )

    async def redeem(self, ctx: Context, message) -> bool:
        """Link the sender from the code their message carries. True when it linked."""
        await self._require_open(ctx)
        if not await tenant_active(self._database, ctx):
            return False
        return await self._link(ctx, self._connection(), message)

    async def _link(self, ctx: Context, connection: ChannelConnection, message) -> bool:
        code = link_code(message)
        if code is None:
            return False
        allowed = await self._store.take_attempt(ctx, connection.kind, message.sender_id)
        # Over the allowance nothing is read in a direct chat, so nobody can guess.
        # A code shown anywhere else is still spent: the store links nobody there.
        if not allowed and message.chat_type == ChatType.DIRECT:
            return False
        link = await self._store.redeem_code(
            ctx, connection.id, code, message.sender_id, message.chat_type,
            message.chat_id or "",
        )
        if link is not None:
            await self.reviewers_changed(ctx)
        return link is not None

    async def reviewers_changed(self, ctx: Context) -> None:
        """A member may decide approvals now: a link, a role grant or a delegation.

        Every waiting run asks its eligible reviewers again. A card already
        sent under its request-and-link key is not sent twice; only a reviewer
        who was not asked yet receives one.
        """
        if self._cards_changed is not None:
            await self._cards_changed(ctx)

    async def _press(self, ctx: Context, connection: ChannelConnection, message) -> str:
        """Decide from one press. What the presser is told."""
        action, _, card_id = (message.button_payload or "").partition(":")
        try:
            card_id = str(UUID(card_id))
        except ValueError:  # not a button of ours
            return _NOT_OPEN
        if action == "edit":
            return await self._begin_edit(ctx, connection, message, card_id)
        return await self._decide(ctx, connection, message.sender_id, action, card_id)

    # -- editing from chat ----------------------------------------------------

    async def _may_edit(self, session, ctx, member_id, request_id, draft_id) -> bool:
        """The one rule of the web and the chat: ``kazsocial_may_edit_request``."""
        return await session.fetch_value(
            "select kazsocial_may_edit_request(%s, %s, %s, %s)",
            (ctx.tenant_id, member_id, request_id, draft_id),
        ) is True

    async def _begin_edit(self, ctx, connection, message, card_id: str) -> str:
        """Open one pending edit for this member and card. It decides nothing."""
        if self._revise is None or self._effects is None or message.chat_type != ChatType.DIRECT:
            return _NOT_OPEN
        await self._require_open(ctx)
        edit_id = new_id()
        draft: list = []

        async def work(session):
            link = await session.fetch_one(
                "select id, member_id from channel_links where connection_id = %s "
                "and external_user_id = %s and verified_at is not null and revoked_at is null",
                (connection.id, message.sender_id),
            )
            if link is None:
                return _NOT_OPEN
            card = await session.fetch_one(
                "select link_id, member_id, status, expires_at, approval_request_id, "
                "draft_id, draft_version, sent_chat_id from channel_approval_cards "
                "where id = %s",
                (card_id,),
            )
            expires = None if card is None else card["expires_at"]
            if (
                card is None or str(card["link_id"]) != str(link["id"])
                or str(card["member_id"]) != str(link["member_id"])
                or card["status"] != "pending"
                or str(card["sent_chat_id"] or "") != str(message.chat_id)
                or (expires is not None and expires <= datetime.now(timezone.utc))
            ):
                return _NOT_OPEN
            if not await self._may_edit(
                session, ctx, link["member_id"], card["approval_request_id"], card["draft_id"],
            ):
                return _EDIT_MAY_NOT
            # One open edit for each link: a new press replaces the earlier one.
            await session.execute(
                "update channel_pending_edits set used_at = now() "
                "where tenant_id = %s and link_id = %s and used_at is null",
                (ctx.tenant_id, link["id"]),
            )
            await session.execute(
                "insert into channel_pending_edits (id, tenant_id, card_id, link_id, "
                "member_id, approval_request_id, draft_id, draft_version, chat_id, expires_at) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, "
                "now() + make_interval(mins => %s))",
                (edit_id, ctx.tenant_id, card_id, link["id"], link["member_id"],
                 card["approval_request_id"], card["draft_id"], card["draft_version"],
                 str(message.chat_id), EDIT_MINUTES),
            )
            draft.append(card["draft_id"])
            return _EDIT_ASK

        told = await self._database.transaction(ctx, work)
        if told == _EDIT_ASK:
            chat = str(message.chat_id)
            root = await self._first_card(ctx, connection, chat, draft[0]) if draft else None
            await self._say(
                ctx, connection, chat, told, f"edit-ask:{edit_id}",
                **_inside(message), **({"root": root} if root else {}),
            )
        return told

    async def _take_edit(self, ctx, connection, message) -> None:
        """The next words of a member with an open edit become the new version, once.

        A command, a file, a group message or a press is never the draft.
        """
        text = (message.text or "").strip()
        if (
            self._revise is None or self._effects is None or not text
            or message.kind is not MessageKind.TEXT or message.files
            or getattr(message, "command", None) or text.startswith("/")
            or message.chat_type != ChatType.DIRECT
        ):
            return
        if not await self.may_send(ctx) or not await self._fits(ctx, connection, message, text):
            return

        async def work(session):
            # Spent first, in one statement: a second message finds nothing.
            edit = await session.fetch_one(
                "update channel_pending_edits set used_at = now() where tenant_id = %s "
                "and link_id = (select id from channel_links where connection_id = %s "
                "and external_user_id = %s and verified_at is not null and revoked_at is null) "
                "and chat_id = %s and used_at is null and expires_at > now() "
                "returning id, card_id, member_id, approval_request_id, draft_id, draft_version",
                (ctx.tenant_id, connection.id, message.sender_id, str(message.chat_id)),
            )
            if edit is None:
                return None, False, ()
            open_card = await session.fetch_value(
                "select id from channel_approval_cards where id = %s and status = 'pending' "
                "and (expires_at is null or expires_at > now())",
                (edit["card_id"],),
            )
            if open_card is None or not await self._may_edit(
                session, ctx, edit["member_id"], edit["approval_request_id"], edit["draft_id"],
            ):
                return edit, False, ()
            # Read before the new version voids them: the cards to close, on every connection.
            old = await session.fetch_all(
                "select distinct c.id, m.connection_id, m.external_chat_id, "
                "m.external_message_id from channel_approval_cards c join channel_messages m "
                "on m.tenant_id = c.tenant_id "
                "and m.approval_request_id = c.approval_request_id "
                "and m.member_id = c.member_id and m.kind = 'card' "
                "and m.direction = 'outbound' "
                "where c.tenant_id = %s and c.draft_id = %s "
                "and c.status = 'pending' and m.external_message_id is not null",
                (ctx.tenant_id, edit["draft_id"]),
            )
            return edit, True, tuple(old)

        edit, allowed, old = await self._database.transaction(ctx, work)
        if edit is None:
            return
        chat, told = str(message.chat_id), _EDIT_GONE
        if allowed and await self._revise(
            ctx, edit["draft_id"], edit["draft_version"], text, edit["member_id"],
        ) is not None:
            told = _EDIT_SAVED
            for card in old:
                await self._close_edited(ctx, card)
            # A new request and new cards for the new version, by the flow loop.
            await self.reviewers_changed(ctx)
        root = await self._first_card(ctx, connection, chat, edit["draft_id"])
        await self._say(
            ctx, connection, chat, told, f"edit-end:{edit['id']}",
            **_inside(message), **({"root": root} if root else {}),
        )

    async def _journal(self, ctx, connection, kind: str, key: str, send) -> None:
        """One journaled message about an edit. A failure is logged, never retried."""

        async def act(record):
            try:
                await send(self._adapter(connection))
            except NotWired as exc:
                raise RefusedBeforeEffect(
                    "This chat app cannot do that. لا يستطيع هذا التطبيق ذلك.",
                    reason="not_wired",
                ) from exc
            return EffectResult(Outcome.DONE, record.id)

        intent = EffectIntent(
            kind=kind, target=str(connection.id), idempotency_key=key,
            request_digest=hashlib.sha256(key.encode()).hexdigest(),
            summary="A message about editing a draft.", workspace_id=connection.workspace_id,
        )
        try:
            await self._effects.perform(ctx, intent, act, autonomous=True)
        except Exception as exc:  # the edit itself stands
            logger.warning("A message about an edit was not sent: %s", type(exc).__name__)

    async def _connection_of(self, ctx, connection_id) -> ChannelConnection | None:
        """This connection or another of the organisation's, when it is on."""
        if str(connection_id) == str(self._connection().id):
            return self._connection()

        async def work(session):
            return await session.fetch_one(
                f"select {CONNECTION_COLUMNS} from channel_connections "
                "where tenant_id = %s and id = %s and status = 'active'",
                (ctx.tenant_id, connection_id),
            )

        row = await self._database.transaction(ctx, work)
        return None if row is None else connection_from_row(row)

    async def _say(
        self, ctx, connection, chat: str, words: str, key: str, *,
        thread: str | None = None, root: str | None = None,
    ) -> None:
        async def send(app):
            ref = await self._thread_of(ctx, connection, chat, root, thread)
            await app.send_message(ctx, connection, chat, OutgoingMessage(
                text=words, locale=_locale(connection.default_locale), thread_ref=ref,
            ))

        await self._journal(ctx, connection, "channel.send", key, send)

    async def _fits(self, ctx, connection, message, text: str) -> bool:
        """Whether the words fit the network. Too long: the limit is named, the edit stays open.

        Counted with the network's ``text_length`` when one is given, otherwise
        in UTF-16 units. A limit that cannot be read takes no words.
        """
        if self._limit is None:
            return True

        async def work(session):
            return await session.fetch_value(
                "select draft_id from channel_pending_edits where tenant_id = %s "
                "and link_id = (select id from channel_links where connection_id = %s "
                "and external_user_id = %s and verified_at is not null and revoked_at is null) "
                "and chat_id = %s and used_at is null and expires_at > now()",
                (ctx.tenant_id, connection.id, message.sender_id, str(message.chat_id)),
            )

        draft_id = await self._database.transaction(ctx, work)
        if draft_id is None:
            return True  # nothing is open, so the claim finds nothing either
        limit = await self._limit(ctx, draft_id)
        if self._length is None:
            units = utf16_units(text)
        else:
            units = await self._length(ctx, draft_id, text)
        if limit is None or units <= limit:
            return True
        await self._say(
            ctx, connection, str(message.chat_id),
            f"Too long: this network takes at most {limit} characters. Send a shorter text. "
            f"النص طويل: أقصى ما تقبله هذه الشبكة {limit} حرفا. أرسل نصا أقصر.",
            f"edit-long:{connection.id}:{message.external_id}", **_inside(message),
        )
        return False

    async def _close_edited(self, ctx, card) -> None:
        """The old card says it was replaced, where the app can change a sent message."""
        connection = await self._connection_of(ctx, card["connection_id"])
        if connection is not None:
            await self._close_card(ctx, connection, card, _EDIT_REPLACED)

    async def _close_card(self, ctx, connection, card, words: str) -> None:
        """Replace one card's text. One attempt for each card and message."""
        if Capability.EDITS not in channel_capabilities(
            connection.kind, self._registries, str(connection.adapter),
        ):
            return
        closed = OutgoingCard(
            title=words, body="", locale=_locale(connection.default_locale),
        )
        await self._journal(
            ctx, connection, "channel.card_edited",
            f"card-edited:{card['id']}:{card['external_message_id']}",
            lambda app: app.update_card(
                ctx, connection, str(card["external_chat_id"]),
                str(card["external_message_id"]), closed,
            ),
        )

    async def _acknowledge(self, ctx, connection, callback_ref, text: str) -> None:
        """Answer one press, once and in time. A failed answer changes nothing.

        It is the answer to the chat app's own request, with fixed words only,
        so it is not a journaled effect and leaves no unknown outcome behind.
        """
        if not callback_ref:
            return
        try:
            await asyncio.wait_for(
                self._adapter(connection).acknowledge(ctx, connection, callback_ref, text),
                _ACK_DEADLINE_S,
            )
        except NotWired:  # this chat app needs no answer
            pass
        except Exception as exc:
            logger.warning("A button press was not answered: %s", type(exc).__name__)

    async def _decide(
        self, ctx: Context, connection: ChannelConnection, sender_id: str, action: str,
        card_id: str,
    ) -> str:
        """One decision, from a button press or a text command, for a linked member.

        What the member is told. A member who may not decide raises.
        """
        if action not in {"approve", "reject"}:
            return _NOT_OPEN
        status = "accepted" if action == "approve" else "rejected"

        async def work(session):
            link = await session.fetch_one(
                "select id, member_id from channel_links where connection_id = %s "
                "and external_user_id = %s and verified_at is not null and revoked_at is null",
                (connection.id, sender_id),
            )
            if link is None:
                return _NOT_OPEN, None
            card = await session.fetch_one(
                "select link_id, member_id, status, expires_at, channel, "
                "approval_request_id from channel_approval_cards where id = %s",
                (card_id,),
            )
            same = (
                card is not None
                and str(card["member_id"]) == str(link["member_id"])
                and str(card["link_id"]) == str(link["id"])
            )
            if not same:
                return _NOT_OPEN, None
            # A second press, or a delivery sent again: the first one stands.
            if card["status"] != "pending":
                closed = {**_RECORDED, "expired": _EXPIRED}
                return closed.get(card["status"], _NOT_OPEN), None
            expires = card["expires_at"]
            if expires is not None and expires <= datetime.now(timezone.utc):
                await session.execute(
                    "update channel_approval_cards set status = 'expired' where id = %s "
                    "and link_id = %s",
                    (card_id, link["id"]),
                )
                return _EXPIRED, None
            # The rule the database would enforce, asked first: a member who may
            # not decide gets a refusal, not the database's own error.
            # The same question the web asks, whichever way they decided before.
            blocked = await session.fetch_value(
                "select kazsocial_approval_refusal(%s, %s, %s)",
                (ctx.tenant_id, link["member_id"], card["approval_request_id"]),
            )
            if blocked is not None:
                return None, str(blocked)
            await session.execute(
                "update channel_approval_cards set status = %s where id = %s and link_id = %s "
                "and channel = %s",
                (status, card_id, link["id"], card["channel"]),
            )
            return _COUNTED, None

        told, blocked = await self._database.transaction(ctx, work)
        if blocked is not None:
            # Raised after the commit, so an expired card stays marked.
            raise PolicyRefused(
                {"the member is not active": _NOT_ACTIVE, "already decided": _ALREADY}.get(
                    blocked, _MAY_NOT_DECIDE,
                ),
                policy_id="approval.member",
            )
        return told

    async def _may_review(self, ctx, member_id, request_id) -> bool:
        """True only when this member may decide this request.

        A failed read raises, so the card is tried again instead of being
        skipped for this reviewer in silence.
        """

        async def work(session):
            return await session.fetch_value(
                "select kazsocial_member_may_review(%s, %s, %s)",
                (ctx.tenant_id, member_id, request_id),
            )

        return await self._database.transaction(ctx, work) is True

    async def _links(self, ctx: Context):
        connection = self._connection()
        return await self._store.card_recipients(ctx, connection.id)

    async def _insert_card(
        self, ctx, request_id, link, draft_id, number, card_id,
    ) -> tuple[str, datetime | None] | None:
        """Store this link's card, or reuse the open one. Its id and expiry.

        A card is stored before it is sent, so a try that failed left one. It is
        reused while nobody has decided it, for the same version. It lasts as
        long as its request. None when the stored one is closed.
        """

        async def work(session):
            # The same transaction that writes the card rechecks the connection,
            # its module and its option under the connection's lock: a removal
            # that commits first wins, and no card is sent.
            if not await self._open_in(session, ctx):
                raise RefusedBeforeEffect(
                    "The channel is switched off. القناة متوقفة.", reason="channel_closed",
                )
            channel_id = self._connection().adapter
            return await session.fetch_one(
                "insert into channel_approval_cards as card "
                "(id, tenant_id, approval_request_id, link_id, "
                "member_id, draft_id, draft_version, channel, sent_chat_id, expires_at) "
                "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, "
                "coalesce(kazsocial_approval_expires_at(%s, %s), now() + interval '1 day')) "
                "on conflict (tenant_id, approval_request_id, link_id) do update "
                "set expires_at = excluded.expires_at, sent_chat_id = excluded.sent_chat_id "
                "where card.status = 'pending' and card.draft_version = excluded.draft_version "
                "returning card.id, card.expires_at",
                (
                    card_id, ctx.tenant_id, request_id, link.id, link.member_id,
                    draft_id, number, channel_id, str(link.direct_chat_id),
                    ctx.tenant_id, request_id,
                ),
            )

        try:
            stored = await self._database.transaction(ctx, work)
        except RefusedBeforeEffect:
            raise
        except Exception as exc:
            # Nothing has left yet. Said as a refusal, the card is claimed and
            # tried again; raised as it is, the journal records an unknown
            # send, and an unknown card is never sent.
            raise RefusedBeforeEffect(
                "The channel could not be read. تعذّرت قراءة القناة.",
                reason="channel_unreadable",
            ) from exc
        return None if stored is None else (str(stored["id"]), stored["expires_at"])

    async def _open_in(self, session, ctx: Context) -> bool:
        """The connection is active and its module and option are on, in this transaction."""
        from kazsocial.modules.profiles.ports import module_of, operation_open_in

        connection = self._connection()
        if connection.enabled is not True:
            return False
        status = await session.fetch_value(
            "select status from channel_connections where id = %s for share",
            (connection.id,),
        )
        if status != "active":
            return False
        option_id = str(connection.adapter)
        module_id = module_of(self._registries, option_id)
        if self._registries is None or module_id is None:
            return False
        return await operation_open_in(session, ctx, module_id, option_id)

    async def _note_sent(self, ctx, link, external_id, text, request_id, effect_id) -> bool:
        """Record a card that left, trying a few times. False when it is still owed."""
        for wait in _NOTE_TRIES_S:
            await asyncio.sleep(wait)
            try:
                await self._note(ctx, link, external_id, text, request_id, effect_id)
                return True
            except Exception as exc:
                logger.warning("A sent card was not recorded: %s", type(exc).__name__)
        return False

    async def _note(self, ctx, link, external_id, text, request_id, effect_id) -> None:
        connection = self._connection()

        async def work(session):
            await session.execute(
                "insert into channel_messages (id, tenant_id, connection_id, direction, "
                "external_chat_id, external_message_id, member_id, kind, body, "
                "approval_request_id, effect_id, sent_at) "
                "values (%s, %s, %s, 'outbound', %s, %s, %s, 'card', %s, %s, %s, now())",
                (
                    new_id(), ctx.tenant_id, connection.id, str(link.direct_chat_id),
                    external_id, link.member_id, text, request_id, effect_id,
                ),
            )

        await self._database.transaction(ctx, work)
