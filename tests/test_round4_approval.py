"""Round 4 of the outside review: approvals, roles, membership, secrets and desks."""

from __future__ import annotations

from uuid import uuid4

import pytest

from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import ConfigError, KillSwitchEngaged, PolicyRefused, RefusedBeforeEffect
from kazsocial.kernel.ids import new_id
from kazsocial.modules.channels.adapters.store_postgres import PostgresChannelLinks
from kazsocial.modules.channels.ports import ChannelConnection, ChatType, SentMessage
from kazsocial.modules.channels.services.desk import ApprovalDesk
from kazsocial.modules.effects.adapters.effects import PostgresEffectJournal
from kazsocial.modules.effects.services.service import EffectService
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.governor.ports import Outcome as GovernorOutcome
from kazsocial.modules.governor.ports import UseKind
from kazsocial.modules.security.adapters.cipher import AesGcmEnvelopeCipher
from kazsocial.modules.security.ports import SecretValue
from kazsocial.modules.storage.ports import CouldNotTell

import test_inbound_events as inbound
import test_private_approval as approval
import test_runtime_repair as repair
from test_runtime_repair import ready, run  # noqa: F401  (the module fixture)


# -- finding 2: a zero-vote approval and a stricter setting --------------------

_KEYS = {"private": "governor.private_approval", "public": "governor.public_approval"}


async def _zero_vote(ready, visibility: str, label: str):
    """A waiting run whose request a policy that needs no person approved."""
    private = visibility == "private"
    action = "conversations.send_private" if private else "conversations.reply"
    world = await repair._matrix_world(
        ready, private=private, action=action, label=f"zero-{label}",
    )
    await approval._set(world, "none", _KEYS[visibility])
    await ready.migrator.execute(
        "insert into approval_policies "
        "(id, tenant_id, action, required_approvals, priority, second_approver) "
        f"values ('{new_id()}', '{world.tenant}', '{action}', 0, 0, false)"
    )
    parts = await repair._matrix_waiting(world)
    world.request, world.waiting, world.proposed = parts.request, parts.waiting, parts.proposed
    return world


async def _ran(world):
    return await world.flows._store.get_run(world.ctx, world.waiting.id)


@pytest.mark.parametrize("visibility", ["private", "public"])
def test_a_zero_vote_approval_sends_while_the_setting_is_none(ready, visibility) -> None:
    async def scenario() -> None:
        world = await _zero_vote(ready, visibility, f"kept-{visibility}")
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == ["First wording."]

    run(scenario())


@pytest.mark.parametrize("value", ["required", None], ids=["required", "unset"])
@pytest.mark.parametrize("visibility", ["private", "public"])
def test_a_zero_vote_approval_ends_when_the_setting_changes(ready, visibility, value) -> None:
    async def scenario() -> None:
        world = await _zero_vote(ready, visibility, f"changed-{visibility}-{value}")
        await approval._set(world, value, _KEYS[visibility])
        await world.flows._resume_completed(world.ctx)
        ended = await _ran(world)
        assert world.sender.sent == []
        assert ended.status.value == "refused"
        (told,) = await approval._told(world, ended.id)
        assert "no longer counts" in told

    run(scenario())


@pytest.mark.parametrize("moment", ["claim", "claimed", "final-gate"])
def test_a_zero_vote_approval_is_asked_again_at_every_step(ready, moment) -> None:
    async def scenario() -> None:
        world = await _zero_vote(ready, "private", f"step-{moment}")
        if moment == "claim":
            allowed = await world.governor.decide(
                world.ctx, world.proposed, UseKind.MENTION, requires_approval=True,
            )
            assert allowed.outcome is GovernorOutcome.ALLOW
            await approval._set(world, "required")
            with pytest.raises(PolicyRefused):
                await world.governor.permit(world.ctx, allowed.id)
            return
        issue = world.governor.permit

        async def then_stricter(ctx, decision_id):
            issued = await issue(ctx, decision_id)
            await approval._set(world, "required")
            return issued

        if moment == "final-gate":
            world.governor.permit = then_stricter
            await world.flows._resume_completed(world.ctx)
        else:
            allowed = await world.governor.decide(
                world.ctx, world.proposed, UseKind.MENTION, requires_approval=True,
            )
            await issue(world.ctx, allowed.id)
            await approval._set(world, "required")
            await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []
        assert (await _ran(world)).status.value == "refused"

    run(scenario())


def test_a_setting_that_cannot_be_read_never_sends_a_zero_vote_approval(ready) -> None:
    async def scenario() -> None:
        world = await _zero_vote(ready, "private", "unreadable")
        allowed = await world.governor.decide(
            world.ctx, world.proposed, UseKind.MENTION, requires_approval=True,
        )
        await ready.migrator.execute("revoke select on tenant_settings from kazsocial_app")
        try:
            with pytest.raises(Exception, match="tenant_settings"):
                await world.governor.permit(world.ctx, allowed.id)
        finally:
            await ready.migrator.execute("grant select on tenant_settings to kazsocial_app")
        assert world.sender.sent == []

    run(scenario())


# -- finding 3: the runtime's role is changed whole or not at all -------------

_OWNER_TABLES = ("users", "user_identities", "user_credentials", "user_sessions")


class _Interrupted:
    """The migrator, failing right after the statement that grants every table."""

    def __init__(self, migrator) -> None:
        self._migrator = migrator

    async def fetch_text(self, sql):
        return await self._migrator.fetch_text(sql)

    async def execute(self, sql):
        grant = "grant select, insert, update, delete on all tables in schema public to "
        at = sql.find(grant)
        if at >= 0:
            end = sql.find(";", at)
            end = len(sql) if end < 0 else end
            sql = f"{sql[:end]};\nselect 1/0{sql[end:]}"
        await self._migrator.execute(sql)


async def _rights(migrator, name: str) -> str:
    """Every table right the role has in effect, and whether it may use the schema."""
    return await migrator.fetch_text(
        "select coalesce(string_agg(c.relname || ':' || p.wanted, ',' order by 1), '') "
        "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "cross join (values ('select'), ('insert'), ('update'), ('delete'), ('truncate')) "
        "as p(wanted) where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm') "
        f"and has_table_privilege('{name}', c.oid, p.wanted)"
    )


async def _role_exists(migrator, name: str) -> bool:
    return await migrator.fetch_text(
        f"select count(*) from pg_roles where rolname = '{name}'") == "1"


def test_an_interrupted_role_change_leaves_nothing_behind(ready) -> None:
    from kazsocial.composition import prepare_runtime_role
    from kazsocial.kernel.errors import ConfigError

    async def scenario() -> None:
        name = f"role_cut_new_{uuid4().hex[:8]}"
        with pytest.raises(ConfigError):
            await prepare_runtime_role(_Interrupted(ready.migrator.migrator), name, "made-up-pass")
        assert not await _role_exists(ready.migrator, name)

        name = f"role_cut_upgrade_{uuid4().hex[:8]}"
        await prepare_runtime_role(ready.migrator.migrator, name, "made-up-pass")
        before = await _rights(ready.migrator, name)
        with pytest.raises(ConfigError):
            await prepare_runtime_role(_Interrupted(ready.migrator.migrator), name, "made-up-pass")
        assert await _rights(ready.migrator, name) == before
        for table in _OWNER_TABLES:
            assert f"{table}:" not in before

    run(scenario())


def test_a_prepared_role_holds_exactly_the_narrow_rights(ready) -> None:
    from kazsocial.composition import prepare_runtime_role

    async def scenario() -> None:
        name = f"role_exact_{uuid4().hex[:8]}"
        await prepare_runtime_role(ready.migrator.migrator, name, "made-up-pass")
        expected = await ready.migrator.fetch_text(
            "select coalesce(string_agg(c.relname || ':' || p.wanted, ',' order by 1), '') "
            "from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            "cross join (values ('select'), ('insert'), ('update'), ('delete')) as p(wanted) "
            "where n.nspname = 'public' and c.relkind in ('r', 'p', 'v', 'm') "
            "and c.relname not in ('users', 'user_identities', 'user_credentials', "
            "'user_sessions') and (p.wanted = 'select' or c.relkind in ('v', 'm') or exists ("
            "select 1 from pg_attribute a where a.attrelid = c.oid "
            "and a.attname = 'tenant_id' and not a.attisdropped))"
        )
        assert await _rights(ready.migrator, name) == expected

    run(scenario())


def test_a_role_that_would_still_reach_sign_ins_is_refused_unchanged(ready) -> None:
    from kazsocial.composition import prepare_runtime_role
    from kazsocial.kernel.errors import ConfigError

    async def scenario() -> None:
        name = f"role_reads_all_{uuid4().hex[:8]}"
        await ready.migrator.execute(
            f"create role {name} nologin;\ngrant pg_read_all_data to {name}")
        with pytest.raises(ConfigError):
            await prepare_runtime_role(ready.migrator.migrator, name, "made-up-pass")
        assert await ready.migrator.fetch_text(
            f"select rolcanlogin from pg_roles where rolname = '{name}'") == "f"

    run(scenario())


# -- finding 6: a retried approval card names the card that was stored ---------


class _FailsOnce:
    """A chat app whose first delivery fails before anything leaves."""

    def __init__(self) -> None:
        self.cards: list = []
        self.failed = False

    async def send_card(self, ctx, connection, chat_id, card):
        del ctx, connection
        if not self.failed:
            self.failed = True
            raise RefusedBeforeEffect("Not now. ليس الآن.", reason="rate_limited")
        self.cards.append(card)
        return SentMessage(external_id=f"msg-{len(self.cards)}", chat_id=chat_id)


async def _desk_world(ready, label: str):
    """A public reply waiting for one person, and a real desk with one linked reviewer."""
    world = await approval._asked(ready, label)
    member = await approval._member(world, "card")
    connection, bot, hook = new_id(), new_id(), new_id()
    await ready.migrator.execute(
        "insert into secret_refs (id, tenant_id, name, purpose) values "
        f"('{bot}', '{world.tenant}', 'bot', 'channel'), "
        f"('{hook}', '{world.tenant}', 'hook', 'channel');\n"
        "insert into channel_connections (id, tenant_id, workspace_id, kind, name, "
        "bot_token_ref_id, signing_secret_ref_id, status) values "
        f"('{connection}', '{world.tenant}', '{world.workspace}', 'channel.telegram', "
        f"'desk', '{bot}', '{hook}', 'active')"
    )
    links = PostgresChannelLinks({"database": ready.app})
    issued = await links.issue_code(world.ctx, member, "channel.telegram", connection)
    await links.redeem_code(world.ctx, connection, issued.code, "u1", ChatType.DIRECT, "u1")
    channel = _FailsOnce()
    desk = ApprovalDesk(
        ready.app, channel, world.governor._open_request, None, links=links,
        registries=ready.started.registries,
        effects=EffectService(
            PostgresEffectJournal({"database": ready.app}),
            PostgresKillSwitch({"database": ready.app}), None,
        ),
    )
    desk.connection = ChannelConnection(
        id=connection, kind="channel.telegram", name="desk", adapter="channel.telegram",
    )
    await ready.migrator.execute(
        "insert into profile_modules (id, tenant_id, module_id, enabled) values "
        f"('{new_id()}', '{world.tenant}', 'channels', true) on conflict do nothing"
    )
    world.member, world.channel, world.real_desk = member, channel, desk
    return world


async def _offer(world):
    draft = await world.store.get_draft(world.ctx, world.draft_id)
    version = (await world.store.versions(world.ctx, world.draft_id))[-1]
    return await world.real_desk.send_card(
        world.ctx, world.interaction, world.request, draft, version,
    )


def test_the_retried_card_can_be_pressed(ready) -> None:
    async def scenario() -> None:
        world = await _desk_world(ready, "card-retry")
        (first,) = await _offer(world)
        assert first.outcome is Outcome.REFUSED and first.retryable
        (second,) = await _offer(world)
        assert second.outcome is Outcome.DONE, second.detail
        (card,) = world.channel.cards
        said = card.buttons[0].payload if card.buttons else card.text_fallback
        card_id = await ready.migrator.fetch_text(
            f"select id from channel_approval_cards where approval_request_id = '{world.request}'")
        assert card_id in said
        await world.real_desk._decide(
            world.ctx, world.real_desk.connection, "u1", "approve", card_id,
        )
        assert await approval._request_row(world, world.request) == "approved 1 true"

    run(scenario())


def test_a_card_that_is_no_longer_open_is_not_offered_again(ready) -> None:
    async def scenario() -> None:
        world = await _desk_world(ready, "card-closed")
        await _offer(world)
        # A card closed while its request still waits, set without the trigger
        # that would close the request with it.
        await ready.migrator.execute(
            "set session_replication_role = replica;\n"
            "update channel_approval_cards set status = 'expired' "
            f"where approval_request_id = '{world.request}';\n"
            "set session_replication_role = origin")
        (second,) = await _offer(world)
        assert second.outcome is Outcome.REFUSED and not second.retryable
        assert world.channel.cards == []

    run(scenario())


# -- finding 7: a suspension ends no approval ----------------------------------


async def _organisation(world, status: str) -> None:
    await world.ready.migrator.execute(
        f"update tenants set status = '{status}' where id = '{world.tenant}'")


async def _approved(ready, label: str):
    world = await approval._asked(ready, label)
    member = await approval._member(world, "a")
    await approval._vote(world, world.request, member)
    world.member = member
    return world


async def _resume_again(world) -> None:
    await world.ready.migrator.execute(
        "update domain_events set next_attempt_at = null where status = 'pending' "
        f"and tenant_id = '{world.tenant}'")
    await world.flows._resume_completed(world.ctx)


@pytest.mark.parametrize(
    "moment", ["before-the-lapse-check", "before-the-claim", "after-the-claim", "in-the-send"],
)
def test_a_suspension_during_a_resume_ends_nothing(ready, moment) -> None:
    async def scenario() -> None:
        world = await _approved(ready, f"suspend-{moment}")
        done = {"value": False}

        async def suspend() -> None:
            if not done["value"]:
                done["value"] = True
                await _organisation(world, "suspended")

        def then_suspend(plain, *, first=False):
            async def wrapped(*args, **kwargs):
                if first:
                    await suspend()
                    return await plain(*args, **kwargs)
                result = await plain(*args, **kwargs)
                await suspend()
                return result

            return wrapped

        if moment == "before-the-lapse-check":
            world.flows._end_if_lapsed = then_suspend(world.flows._end_if_lapsed, first=True)
        elif moment == "before-the-claim":
            world.governor._claim_approval = then_suspend(
                world.governor._claim_approval, first=True)
        elif moment == "after-the-claim":
            world.governor._claim_approval = then_suspend(world.governor._claim_approval)
        else:
            world.governor.permit = then_suspend(world.governor.permit)
        try:
            await world.flows._resume_completed(world.ctx)
        except KillSwitchEngaged:
            pass
        assert done["value"] and world.sender.sent == []
        assert (await approval._run_of(world)).status.value == "waiting_for_approval"
        assert await world.ready.migrator.fetch_text(
            f"select status from approval_requests where id = '{world.request}'") == "approved"

        await _organisation(world, "active")
        await _resume_again(world)
        assert world.sender.sent == ["First wording."]
        assert (await approval._run_of(world)).status.value == "done"

    run(scenario())


def test_an_approver_who_left_during_a_suspension_still_ends_the_approval(ready) -> None:
    async def scenario() -> None:
        world = await _approved(ready, "suspend-left")
        await _organisation(world, "suspended")
        await approval._status(world, world.member, "removed")
        await _organisation(world, "active")
        await world.flows._resume_completed(world.ctx)
        assert world.sender.sent == []
        assert (await approval._run_of(world)).status.value == "refused"

    run(scenario())


def test_a_suspension_before_a_claimed_send_is_recovered_ends_nothing(ready) -> None:
    async def scenario() -> None:
        world = await _approved(ready, "suspend-recovered")
        claim = world.governor.permit

        async def lost_after_the_claim(ctx, decision_id):
            await claim(ctx, decision_id)
            raise CouldNotTell("the worker stopped")

        world.governor.permit = lost_after_the_claim
        await world.flows._resume_completed(world.ctx)
        world.governor.permit = claim
        recover = world.governor._permit_for_claimed
        done = {"value": False}

        async def suspend_first(ctx, decision_id, key):
            done["value"] = True
            await _organisation(world, "suspended")
            return await recover(ctx, decision_id, key)

        world.governor._permit_for_claimed = suspend_first
        try:
            await _resume_again(world)
        except KillSwitchEngaged:
            pass
        assert done["value"] and world.sender.sent == []
        assert (await approval._run_of(world)).status.value == "waiting_for_approval"

        world.governor._permit_for_claimed = recover
        await _organisation(world, "active")
        await _resume_again(world)
        assert world.sender.sent == ["First wording."]
        assert (await approval._run_of(world)).status.value == "done"

    run(scenario())


# -- finding 8: a reviewer who was removed and invited again --------------------


async def _removed_and_back(world, member) -> None:
    """What removal and ``kazsocial_add_member`` do to the member's row."""
    await world.ready.migrator.execute(
        f"delete from member_roles where member_id = '{member}';\n"
        f"update members set status = 'removed', removed_at = now() where id = '{member}'"
    )
    await world.ready.migrator.execute(
        "update members set status = 'active', joined_at = now(), removed_at = null "
        f"where id = '{member}'")


def test_a_returned_reviewers_old_vote_does_not_count(ready) -> None:
    async def scenario() -> None:
        world = await approval._asked(ready, "returned-pending", needed=2)
        first, second = [await approval._member(world, n) for n in ("a", "b")]
        await approval._vote(world, world.request, first)
        await _removed_and_back(world, first)
        await approval._vote(world, world.request, second)
        assert await approval._request_row(world, world.request) == "pending 1 false"

    run(scenario())


def test_an_approved_reply_closes_when_its_approver_left_and_came_back(ready) -> None:
    async def scenario() -> None:
        world = await _approved(ready, "returned-approved")
        await _removed_and_back(world, world.member)
        await world.flows._resume_completed(world.ctx)
        ended = await approval._run_of(world)
        assert world.sender.sent == [] and ended.status.value == "refused"
        (told,) = await approval._told(world, ended.id)
        assert "an approver left" in told

    run(scenario())


# -- finding 9: a previous secret that cannot be read is not a destroyed one ----


class _ShutForOne(AesGcmEnvelopeCipher):
    """The real cipher, failing to open the second secret it is asked for.

    The vault reads the current version first and the previous one second.
    """

    def __init__(self, config, then=None) -> None:
        super().__init__(config)
        self.opened = 0
        self.then = then

    async def open(self, ctx, sealed, *, aad):
        self.opened += 1
        if self.opened == 2:
            if self.then is not None:
                await self.then()
            raise ConfigError("The sealed value could not be opened. تعذّر فتح القيمة المختومة.")
        return await super().open(ctx, sealed, aad=aad)


async def _rotated(ready):
    ctx, _store = await inbound._org(ready)
    vault = inbound._vault(ready)
    ref = await vault.put(ctx, "hook", SecretValue("made-old"), purpose="webhook")
    await vault.rotate(ctx, ref, SecretValue("made-new"))
    return ctx, vault, ref


def test_an_unreadable_previous_secret_is_not_left_out(ready) -> None:
    async def scenario() -> None:
        ctx, vault, ref = await _rotated(ready)
        vault.config["cipher"] = _ShutForOne(vault.config)
        with pytest.raises(ConfigError):
            await vault.resolve_accepted(ctx, ref)

    run(scenario())


def test_a_previous_secret_destroyed_between_the_reads_is_left_out(ready) -> None:
    async def scenario() -> None:
        ctx, vault, ref = await _rotated(ready)

        async def destroy() -> None:
            await inbound._vault(ready).destroy_version(ctx, ref, 1)

        vault.config["cipher"] = _ShutForOne(vault.config, destroy)
        accepted = await vault.resolve_accepted(ctx, ref)
        assert [value.reveal() for value in accepted] == ["made-new"]

    run(scenario())


# -- finding 10: a chat platform that is switched off ---------------------------


def test_a_switched_off_platform_does_not_hold_the_others(ready) -> None:
    from kazsocial.composition import DeskDirectory

    async def scenario() -> None:
        world = await repair._card_world(ready)
        tenant = repair._RESUME_TENANT
        teams, secret = await repair._second_channel(ready, "channel.teams", "teams")
        second = await repair._reviewer(ready, tenant, "second")
        await repair._link_member(ready, second, teams, "teams-user", "chat-teams")
        telegram = repair._PressCards(ready.vault, "chat-resume", "staff-resume", "hook-secret")
        teams_app = repair._PressCards(ready.vault, "chat-teams", "teams-user", secret)
        directory = DeskDirectory(
            ready.app, world.store,
            repair._Channels({"channel.telegram": telegram, "channel.teams": teams_app}),
            world.governor._open_request, world.governor._mark_executed,
            registries=ready.started.registries, effects=world.flows._effects,
        )
        case = await repair._waiting_card_run(ready, world, "off-1", "The wording.")
        interaction = await world.store.get_interaction(world.ctx, case.interaction)
        draft = await world.store.get_draft(world.ctx, case.draft)
        version = (await world.store.versions(world.ctx, case.draft))[-1]

        async def switch(option: str, on: bool) -> None:
            await ready.migrator.execute(
                f"select set_config('kazsocial.tenant_id', '{tenant}', false);\n"
                "delete from profile_options "
                f"where tenant_id = '{tenant}' and option_id = '{option}';\n"
                "insert into profile_options (id, tenant_id, option_id, enabled) values "
                f"('{new_id()}', '{tenant}', '{option}', {str(on).lower()});\n"
                "reset kazsocial.tenant_id;")

        async def open_it():
            return await directory.open_request(world.ctx, interaction, draft, version)

        async def send_it():
            return await directory.send_card(
                world.ctx, interaction, case.request, draft, version)

        await switch("channel.telegram", False)
        assert str((await directory.desk_for(world.ctx)).connection.id) == str(teams)
        assert await open_it() == case.request
        delivered = await send_it()
        assert [item.outcome for item in delivered] == [Outcome.DONE]
        assert telegram.cards == [] and len(teams_app.cards) == 1

        # Nothing open: the web queue holds the request, the same one, and no
        # card leaves. Sending cards refuses, so the run waits.
        await switch("channel.teams", False)
        assert await open_it() == case.request
        with pytest.raises(PolicyRefused) as refused:
            await send_it()
        assert refused.value.policy_id == "channels.desk"
        assert telegram.cards == [] and len(teams_app.cards) == 1

        # Only the open desk has nobody to ask: not said as asked.
        await switch("channel.teams", True)
        await ready.migrator.execute(
            f"update channel_links set revoked_at = now() where connection_id = '{teams}'")
        with pytest.raises(PolicyRefused):
            await send_it()

        # A desk that cannot be read is not a desk that is off.
        async def unread(ctx):
            raise CouldNotTell("the connection")

        directory.desks[str(world.connection)]._open = unread
        for call in (open_it, send_it):
            with pytest.raises(CouldNotTell):
                await call()

    run(scenario())


# -- finding 23: the example leaves another installation's role alone ----------


def test_the_first_reply_script_leaves_an_existing_role_alone(ready, tmp_path) -> None:
    import subprocess
    import sys
    from pathlib import Path
    import psycopg
    from psycopg.conninfo import make_conninfo

    script = Path(__file__).resolve().parents[1] / "scripts" / "first_reply.py"
    owner = ready.migrator.config["secrets"]._values[repair._REF]
    database = f"kazsocial_test_first_{uuid4().hex[:8]}"
    # The runtime role of the installation that is already on this server.
    installed = ready.vault._values[repair._APP_REF]
    with psycopg.connect(owner, autocommit=True) as admin:
        admin.execute(f"create database {database}")
        try:
            dsn = tmp_path / "owner.dsn"
            dsn.write_text(make_conninfo(owner, dbname=database), encoding="utf-8")
            done = subprocess.run(
                [sys.executable, "-X", "utf8", str(script), str(dsn)],
                capture_output=True, check=False, timeout=300, cwd=tmp_path,
            )
            assert done.returncode == 0, done.stderr.decode("utf-8", "replace")[-3000:]
            with psycopg.connect(installed):
                pass  # its password still opens the database
        finally:
            admin.execute(f"drop database {database} with (force)")
