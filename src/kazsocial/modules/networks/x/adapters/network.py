"""X as a network. The class implements conversations' NetworkPort. Nothing is wired.

``ports.py`` of this module holds only what X alone has. The floors are
``kinds.FLOORS``. ``floors`` returns them once this adapter is wired.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from uuid import UUID

from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import EffectResult, Outcome
from kazsocial.kernel.errors import ConfigError, PolicyRefused
from kazsocial.kernel.i18n import Bilingual
from kazsocial.kernel.ids import WorkspaceId, new_id
from kazsocial.kernel.permit import Permit
from kazsocial.kernel.text import fold
from kazsocial.modules.conversations.ports import (
    AccountStatus,
    ConnectedAccount,
    ConnectedAccountId,
    ConnectStart,
    FetchResult,
    FloorVerdict,
    NetworkCapabilities,
    NetworkDeletion,
    NetworkFloor,
    NetworkId,
    NetworkPort,
    OutgoingContent,
    PersonProfile,
    ProposedAction,
    ReceivedInteraction,
    ReplyWindow,
    is_opt_out,
)
from kazsocial.modules.networks.x.ports import XDmMessage, XPostRef, XPostRequest, XUserRef
from kazsocial.modules.effects.ports import EffectId
from kazsocial.modules.networks.x.adapters.webhooks import EVENT_EFFECTS


class XNetwork(Adapter, NetworkPort):
    """X, behind NetworkPort. The Personal path's methods run; the rest raise NotWired."""

    #: A deletion in a delivery is not a message.
    EVENT_EFFECTS = EVENT_EFFECTS

    option_id = "x.network"
    #: What build_runtime lends this adapter, and no more.
    runtime_needs = {
        "store": ("save_account", "get_account", "get_person", "get_interaction"),
        "journal": ("get",),
        "flows": ("runs_for_interaction",),
    }

    @classmethod
    def for_check(cls) -> dict[str, object]:
        """A recording client for the check. It stays in the process and does not call X."""

        class _Recorded:
            async def reply_to_post(
                self, ctx: Context, account_id: object, post: object, request: object,
                *, effect_id: EffectId,
            ) -> EffectResult:
                del ctx, account_id, post, request
                return EffectResult(Outcome.DONE, effect_id, external_id="sim-reply")

            async def send_dm(
                self, ctx: Context, account_id: object, person: object, message: object,
                *, effect_id: EffectId,
            ) -> EffectResult:
                del ctx, account_id, person, message
                return EffectResult(Outcome.DONE, effect_id, external_id="sim-dm")

        return {"api": _Recorded()}

    async def capabilities(self, ctx: Context, account_id: ConnectedAccountId) -> NetworkCapabilities:
        remaining = None
        if self.config.get("database") is not None:
            remaining = await _posts_remaining(self, ctx, account_id)
        extras = {} if remaining is None else {"posts_remaining": remaining}
        return NetworkCapabilities(
            network=NetworkId("x.network"), public_replies=True, private_messages=True,
            public_posts=True, extras=extras,
        )

    async def floors(self, ctx: Context) -> tuple[NetworkFloor, ...]:
        del ctx
        known = {item.id: item for item in _FLOORS}
        return tuple(
            known.get(floor_id) or NetworkFloor(
                id=floor_id, title=Bilingual("A floor of this network", "قاعدة من هذه الشبكة"),
                actions=(),
            )
            for floor_id in _DECLARED_FLOORS
        )

    async def check(self, ctx: Context, proposed: ProposedAction) -> tuple[FloorVerdict, ...]:
        if not isinstance(proposed, ProposedAction):
            return tuple(
                _verdict(floor_id, False, "The proposal is missing.", "الاقتراح غير موجود.")
                for floor_id in _DECLARED_FLOORS
            )
        return await _check(self, ctx, proposed)

    async def start_connect(self, ctx: Context, workspace_id: WorkspaceId, redirect_uri: str) -> ConnectStart:
        del ctx, redirect_uri
        state = str(new_id())
        self.config.setdefault("states", {})[state] = workspace_id
        return ConnectStart(
            authorization_url=f"http://127.0.0.1/sim/{state}", state=state,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )

    async def finish_connect(self, ctx: Context, state: str, code: str) -> ConnectedAccount:
        del code
        workspace_id = self.config.get("states", {}).get(state)
        if workspace_id is None:
            raise ConfigError("The connect state is unknown. حالة الربط غير معروفة.")
        owner = getattr(self.config.get("api"), "_sim", {}).get("owner")
        if owner is None:
            raise ConfigError("Seed the simulator account first. ازرع حساب المحاكي أولا.")
        account = ConnectedAccount(
            id=ConnectedAccountId(new_id()), workspace_id=workspace_id, network=NetworkId("x.network"),
            external_id=str(owner.id), handle=owner.username, status=AccountStatus.CONNECTED,
            connected_at=datetime.now(timezone.utc), display_name=owner.name,
            # X states no time limit. Its limit is the interaction: _asked.
            reply_window=ReplyWindow.NONE,
        )
        saved = await self.config["store"].save_account(ctx, account)
        account = await self.config["store"].get_account(ctx, saved)
        await _x_details(self, ctx, account)
        return account

    async def disconnect(self, ctx: Context, account_id: ConnectedAccountId) -> None:
        self._not_wired()

    @tenantless
    async def verify_webhook(self, headers: Mapping[str, str], body: bytes) -> bool:
        """An empty or unproved signature is false. This does not call X."""
        del headers, body
        return False

    @tenantless
    async def accept_challenge(self, query: Mapping[str, str]) -> str | None:
        """X's poll path has no handshake echo."""
        del query
        return None

    @tenantless
    async def receive(self, headers: Mapping[str, str], body: bytes) -> tuple[ReceivedInteraction, ...]:
        """No payload is parsed into an interaction. Nothing is invented."""
        del headers, body
        return ()

    async def fetch_new(
        self, ctx: Context, account_id: ConnectedAccountId, cursor: str | None,
    ) -> FetchResult:
        self._not_wired()

    async def conversation(
        self, ctx: Context, account_id: ConnectedAccountId, external_id: str,
    ) -> tuple[ReceivedInteraction, ...]:
        self._not_wired()

    async def publish(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, content: OutgoingContent,
    ) -> EffectResult:
        self._not_wired()

    async def reply(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, in_reply_to_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        _require_permit(ctx, permit, "conversations.reply", account_id)
        effect_id = content.extras.get("effect_id")
        if effect_id is None:
            raise ConfigError("The reply has no effect id. الرد بلا معرّف إجراء.")
        return await self.config["api"].reply_to_post(
            ctx, account_id, XPostRef(in_reply_to_external_id), XPostRequest(text=content.text),
            effect_id=effect_id,
        )

    async def send_private(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, conversation_external_id: str,
        content: OutgoingContent,
    ) -> EffectResult:
        _require_permit(ctx, permit, "conversations.send_private", account_id)
        effect_id = content.extras.get("effect_id")
        if effect_id is None:
            raise ConfigError("The message has no effect id. الرسالة بلا معرّف إجراء.")
        return await self.config["api"].send_dm(
            ctx, account_id, XUserRef(conversation_external_id), XDmMessage(text=content.text),
            effect_id=effect_id,
        )

    async def delete(
        self, ctx: Context, permit: Permit, account_id: ConnectedAccountId, external_id: str,
    ) -> EffectResult:
        self._not_wired()

    async def reconcile(
        self, ctx: Context, account_id: ConnectedAccountId, effect_id: EffectId,
    ) -> EffectResult:
        record = await self.config["journal"].get(ctx, effect_id)
        external = None if record is None else record.external_id
        if external is None:
            return EffectResult(Outcome.UNKNOWN, effect_id, detail="Still unknown. ما زالت غير معروفة.")
        post = await self.config["api"].get_post(ctx, account_id, XPostRef(external))
        if post is None:
            return EffectResult(Outcome.REFUSED, effect_id, detail="The post is absent. المنشور غير موجود.")
        return EffectResult(Outcome.DONE, effect_id, external_id=external)

    async def lookup_person(
        self, ctx: Context, account_id: ConnectedAccountId, external_user_id: str,
    ) -> PersonProfile | None:
        self._not_wired()

    async def deletions(
        self, ctx: Context, account_id: ConnectedAccountId, since: datetime,
    ) -> tuple[NetworkDeletion, ...]:
        self._not_wired()


def _require_permit(ctx: Context, permit: Permit, action: str, account_id: ConnectedAccountId) -> None:
    now = datetime.now(timezone.utc)
    if permit.allows(ctx.tenant_id, action, "x.network", str(account_id), now):
        return
    raise PolicyRefused("The permit does not cover this. التصريح لا يغطي هذا.", policy_id="governor.permit")


def _effect(value: object) -> EffectId:
    return EffectId(UUID(str(value)))


#: The same ids as ``kinds.FLOORS``. An adapter may not import ``kinds``.
_DECLARED_FLOORS = (
    "x.floor.engaged_first",
    "x.floor.one_reply",
    "x.floor.post_quota",
    "x.floor.no_uninvited_mention",
    "x.floor.private_after_contact",
    "x.floor.user_initiated_like",
    "x.floor.user_initiated_follow",
    "x.floor.user_initiated_list",
    "x.floor.user_initiated_hide",
    "x.floor.automated_label",
    "x.floor.show_before_send",
    "x.floor.no_impersonation",
    "x.floor.no_sensitive_event",
)


def _cover(found: tuple[FloorVerdict, ...]) -> tuple[FloorVerdict, ...]:
    """One verdict for every floor this network declares.

    A floor this action does not evaluate is allowed. The evaluated floors
    stay first, so the first refusal is still the floor that failed.
    """
    seen = {item.floor_id for item in found}
    rest = tuple(_verdict(floor_id, True, "", "") for floor_id in _DECLARED_FLOORS if floor_id not in seen)
    return found + rest


def _verdict(floor_id: str, allowed: bool, en: str, ar: str) -> FloorVerdict:
    reason = None if allowed else Bilingual(en, ar)
    return FloorVerdict(floor_id=floor_id, allowed=allowed, reason=reason)


def _floor(floor_id: str, en: str, ar: str, actions: tuple[str, ...]) -> NetworkFloor:
    return NetworkFloor(id=floor_id, title=Bilingual(en, ar), actions=actions)


_FLOORS = (
    _floor("x.floor.engaged_first", "Reply only after the person engaged",
           "الرد فقط بعد أن يبدأ الشخص", ("conversations.reply",)),
    _floor("x.floor.one_reply", "One reply per interaction", "رد واحد لكل تفاعل",
           ("conversations.reply", "conversations.send_private")),
    _floor("x.floor.post_quota", "The post quota is not used up", "حصة المنشورات لم تنفد",
           ("conversations.reply", "conversations.send_private")),
    _floor("x.floor.automated_label", "The account is labelled as automated",
           "الحساب موسوم بأنه آلي", ("conversations.reply", "conversations.send_private")),
    _floor("x.floor.no_uninvited_mention", "No uninvited mention", "لا إشارة بدون دعوة",
           ("conversations.reply",)),
    _floor("x.floor.private_after_contact", "A private message only after they wrote",
           "رسالة خاصة فقط بعد أن يكتب الشخص", ("conversations.send_private",)),
    _floor("conversations.floor.private_opt_out", "Opt-out words stop private messages",
           "كلمات إيقاف الرسائل الخاصة توقفها", ("conversations.send_private",)),
)

_ENGAGED = frozenset({
    "conversations.mention", "conversations.summon", "conversations.public_reply",
})
_AT = __import__("re").compile(r"@([^\s@]+)")


def _db(adapter):
    found = adapter.config.get("database")
    if found is None:
        raise ConfigError("The database is not configured. قاعدة البيانات غير مهيأة.")
    return found


async def _posts_remaining(adapter, ctx, account_id):
    async def work(session):
        return await session.fetch_value(
            "select remaining from x_quota_ledger where x_account_id = %s and kind = 'post_cap' "
            "and window_end > now() order by window_end limit 1",
            (account_id,),
        )

    found = await _db(adapter).transaction(ctx, work)
    return None if found is None else int(found)


async def _x_details(adapter, ctx, account: ConnectedAccount) -> None:
    label = str(adapter.config.get("automated_label", "present"))
    checked = None if label == "unknown" else datetime.now(timezone.utc)
    app_id = new_id()

    async def work(session):
        await session.execute(
            "insert into x_apps (id, tenant_id, name, workspace_id, environment, api_plan) "
            "values (%s, %s, %s, %s, 'development', 'basic')",
            (app_id, ctx.tenant_id, f"sim-{account.id}", account.workspace_id),
        )
        await session.execute(
            "insert into x_account_details (id, tenant_id, network, x_app_id, automated_label, "
            "label_checked_at) values (%s, %s, 'x.network', %s, %s, %s)",
            (account.id, ctx.tenant_id, app_id, label, checked),
        )

    await _db(adapter).transaction(ctx, work)


async def _check(adapter, ctx, proposed: ProposedAction) -> tuple[FloorVerdict, ...]:
    store = adapter.config["store"]
    if proposed.action == "conversations.send_private":
        asked = await _asked(adapter, ctx, proposed)
        held = await _slot_held(adapter, ctx, proposed.interaction_id)
        opted = False
        if proposed.person_id is not None:
            person = await store.get_person(ctx, proposed.person_id)
            opted = "never_reply" in person.tags or is_opt_out(proposed.text)
        return _cover((
            _verdict("x.floor.private_after_contact", asked,
                     "A private message only answers one they sent.",
                     "الرسالة الخاصة ترد فقط على رسالة أرسلها الشخص."),
            _verdict("x.floor.one_reply", not held, "One reply per interaction.", "رد واحد لكل تفاعل."),
            _verdict("conversations.floor.private_opt_out", not opted,
                     "Opt-out words stop private messages.", "كلمات إيقاف الرسائل الخاصة توقفها."),
            await _label(adapter, ctx, proposed.account_id),
            await _quota(adapter, ctx, proposed.account_id),
        ))
    interaction = None
    if proposed.interaction_id is not None:
        interaction = await store.get_interaction(ctx, proposed.interaction_id)
    engaged = interaction is not None and interaction.kind in _ENGAGED
    held = await _slot_held(adapter, ctx, proposed.interaction_id)
    handles = set()
    account = await store.get_account(ctx, proposed.account_id)
    handles.add(fold(account.handle))
    if interaction is not None and interaction.person_id is not None:
        person = await store.get_person(ctx, interaction.person_id)
        handles.add(fold(person.handle))
    return _cover((
        _verdict("x.floor.engaged_first", engaged,
                 "Reply only after the person engaged.", "الرد فقط بعد أن يبدأ الشخص."),
        _verdict("x.floor.one_reply", not held, "One reply per interaction.", "رد واحد لكل تفاعل."),
        await _label(adapter, ctx, proposed.account_id),
        await _quota(adapter, ctx, proposed.account_id),
        _uninvited(proposed.text, handles),
    ))


def _uninvited(text: str, allowed: set[str]) -> FloorVerdict:
    bad = any(fold(handle) not in allowed for handle in _AT.findall(text))
    return _verdict(
        "x.floor.no_uninvited_mention", not bad, "No uninvited mention.", "لا إشارة بدون دعوة.",
    )


async def _quota(adapter, ctx, account_id) -> FloorVerdict:
    remaining = await _posts_remaining(adapter, ctx, account_id)
    return _verdict(
        "x.floor.post_quota", remaining is None or remaining > 0,
        "The post quota is used up.", "حصة المنشورات نفدت.",
    )


async def _label(adapter, ctx, account_id) -> FloorVerdict:
    async def work(session):
        return await session.fetch_value(
            "select automated_label from x_account_details where id = %s", (account_id,),
        )

    found = await _db(adapter).transaction(ctx, work)
    return _verdict(
        "x.floor.automated_label", found == "present",
        "The account is labelled as automated.", "الحساب موسوم بأنه آلي.",
    )


async def _slot_held(adapter, ctx, interaction_id) -> bool:
    if interaction_id is None:
        return False
    flows = adapter.config.get("flows")
    if flows is None:
        return False
    holding = {"queued", "running", "done", "unknown"}
    actions = {"flows.answer", "flows.send_private"}
    runs = await flows.runs_for_interaction(ctx, interaction_id)
    return any(run.action_id in actions and run.status.value in holding for run in runs)


async def _asked(adapter, ctx, proposed: ProposedAction) -> bool:
    """Whether this send answers a private message this person sent this account.

    X: once an interaction the person started has ended, no follow-up without
    their permission. An earlier private message is therefore no permission.
    """
    if proposed.person_id is None or proposed.interaction_id is None:
        return False
    found = await adapter.config["store"].get_interaction(ctx, proposed.interaction_id)
    return (
        found.kind == "conversations.private_message"
        and found.person_id == proposed.person_id
        and found.account_id == proposed.account_id
    )
