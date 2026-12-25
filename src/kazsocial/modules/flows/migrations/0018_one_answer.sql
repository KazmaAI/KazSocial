-- 0018_one_answer: one platform message gets one answer, on whichever
-- connection of the account it arrives.
--
-- post_key names the platform message, not the account row (see
-- kazsocial_answer_key in conversations), so this holds across a withdrawn
-- connection and the one made after it.

create unique index flow_answers_message_idx on flow_answers (tenant_id, post_key);

-- THE LIFE OF A RESERVATION. A reservation (flow_answers) lives exactly as long
-- as something may still be, or was, delivered:
--   a run that can still send, or did (every status but refused and failed), or
--   a send of its effect that may still land, or has (effects 0015).
-- One function ends it. It is called when its waiting run is erased, when its
-- send is settled on a closed connection, and when another connection of the
-- platform account finds it in the way. An open connection's own refused send
-- is released by the sender, as before.
create function kazsocial_flows_release_if_unsent(p_tenant uuid, p_answer uuid)
    returns void
    language plpgsql
    as $$
begin
    -- The row first, whatever it says now. What decides is read after that, in a
    -- new statement: it sees what committed while this waited.
    perform 1 from flow_answers where tenant_id = p_tenant and id = p_answer for update;
    perform 1 from flow_answers a
        where a.tenant_id = p_tenant and a.id = p_answer
          and (a.effect_id is null or kazsocial_effect_undelivered(p_tenant, a.effect_id))
          and not exists (
              select 1 from flow_runs r
              where r.tenant_id = a.tenant_id and r.answer_id = a.id
                and r.status not in ('refused', 'failed'));
    if not found then
        return;
    end if;
    -- A refused run stays: only its link goes, or the delete would take it.
    update flow_runs set answer_id = null where tenant_id = p_tenant and answer_id = p_answer;
    delete from flow_answers where tenant_id = p_tenant and id = p_answer;
end;
$$;

create index flow_answers_effect_idx on flow_answers (tenant_id, effect_id);

-- The dead reservations other, closed connections still hold for one message.
create function kazsocial_flows_clear_closed(p_tenant uuid, p_post_key text, p_account uuid)
    returns void
    language plpgsql
    as $$
declare
    held record;
begin
    for held in
        select id from flow_answers
        where tenant_id = p_tenant and post_key = p_post_key and account_id <> p_account
          and kazsocial_account_closed(tenant_id, account_id)
        order by id
    loop
        perform kazsocial_flows_release_if_unsent(p_tenant, held.id);
    end loop;
end;
$$;

-- A message already answered, or with a reply reserved, on an earlier
-- connection gets no work on the new one.
create function kazsocial_flows_answered_before()
    returns trigger
    language plpgsql
    as $$
declare
    v_key text := kazsocial_answer_key(NEW.tenant_id, NEW.interaction_id);
begin
    -- Not while a release is making this very row due: it cannot be written twice.
    if TG_OP = 'UPDATE' then
        if OLD.status <> 'cancelled'
                or OLD.last_error is distinct from 'answered on an earlier connection' then
            perform kazsocial_flows_clear_closed(NEW.tenant_id, v_key, NEW.account_id);
        end if;
    else
        perform kazsocial_flows_clear_closed(NEW.tenant_id, v_key, NEW.account_id);
    end if;
    -- Locked: a release of it waits until this decision is stored, and then
    -- finds the cancelled work and makes it due.
    perform 1 from flow_answers a
        where a.tenant_id = NEW.tenant_id and a.post_key = v_key
          and a.account_id <> NEW.account_id
        for key share;
    if found then
        NEW.status := 'cancelled';
        NEW.claimed_at := null;
        NEW.claim_token := null;
        NEW.claim_expires_at := null;
        NEW.next_attempt_at := null;
        NEW.last_error := 'answered on an earlier connection';
    end if;
    return NEW;
end;
$$;

create trigger conv_intake_work_answered
    before insert or update of status on conv_intake_work
    for each row when (NEW.status = 'pending')
    execute function kazsocial_flows_answered_before();

create function kazsocial_flows_clear_before_reserving()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_flows_clear_closed(NEW.tenant_id, NEW.post_key, NEW.account_id);
    return NEW;
end;
$$;

create trigger flow_answers_clear_closed
    before insert on flow_answers
    for each row execute function kazsocial_flows_clear_before_reserving();

create function kazsocial_uuid_or_null(p_text text)
    returns uuid
    language sql
    immutable
    as $$
    select case when p_text ~ '^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$'
        then p_text::uuid end
$$;

-- Whether an attempt to answer this message, made on another connection of the
-- platform account, may still land or has (effects 0013).
create function kazsocial_flows_may_land_elsewhere(p_tenant uuid, p_interaction uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from kazsocial_message_copies(p_tenant, p_interaction) c
        where c.interaction_id <> p_interaction
          and kazsocial_effect_may_land(
              p_tenant, c.account_id, c.interaction_id::text, '') is not null
    )
$$;

-- No approval is asked, and no reply reserved, while such an attempt may land.
create function kazsocial_flows_waiting_elsewhere()
    returns trigger
    language plpgsql
    as $$
begin
    if kazsocial_flows_may_land_elsewhere(NEW.tenant_id, NEW.interaction_id) then
        raise exception using errcode = 'unique_violation',
            constraint = 'flow_answers_message_idx',
            message = 'an attempt on another connection may still land';
    end if;
    return NEW;
end;
$$;

create trigger flow_runs_answered_elsewhere
    before insert on flow_runs
    for each row when (NEW.status = 'waiting_for_approval' and NEW.interaction_id is not null)
    execute function kazsocial_flows_waiting_elsewhere();

-- A run removed while it waited: its reservation ends if nothing was delivered.
create function kazsocial_flows_release_unsent()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_flows_release_if_unsent(OLD.tenant_id, OLD.answer_id);
    return OLD;
end;
$$;

create trigger flow_runs_release_unsent
    after delete on flow_runs
    for each row when (OLD.status = 'waiting_for_approval' and OLD.answer_id is not null)
    execute function kazsocial_flows_release_unsent();

-- The other order: the run went first, and its send is settled afterwards. In
-- the transaction that settles it, so no stop can come between.
create function kazsocial_flows_release_settled()
    returns trigger
    language plpgsql
    as $$
declare
    held record;
begin
    for held in
        select id from flow_answers
        where tenant_id = NEW.tenant_id and effect_id = NEW.id
          and kazsocial_account_closed(tenant_id, account_id)
    loop
        perform kazsocial_flows_release_if_unsent(NEW.tenant_id, held.id);
    end loop;
    return NEW;
end;
$$;

create trigger flow_answers_effect_settled
    after update of status on effect_journal
    for each row when (NEW.status in ('refused', 'failed', 'reconciled_absent', 'abandoned'))
    execute function kazsocial_flows_release_settled();

-- However a reservation is released, the work it held back is due again.
create function kazsocial_flows_requeue_released()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_requeue_answered(OLD.tenant_id, OLD.post_key);
    return OLD;
end;
$$;

create trigger flow_answers_requeue
    after delete on flow_answers
    for each row execute function kazsocial_flows_requeue_released();

-- As 0016. One claim at a time for one message, on every connection, and none
-- while another connection's attempt may land.
create or replace function kazsocial_claim_delivery(
    p_tenant uuid,
    p_answer uuid,
    p_account uuid,
    p_post_key text,
    p_effect uuid,
    p_workspace uuid,
    p_kind text,
    p_target text,
    p_idempotency_key text,
    p_digest text,
    p_summary text,
    p_actor_kind text,
    p_actor_id uuid
) returns boolean
language plpgsql
as $$
declare
    got uuid;
    existing uuid;
    unread uuid;
begin
    -- One claim at a time for one slot, so that two late workers cannot both
    -- look, find nothing and pass.
    perform pg_advisory_xact_lock(hashtextextended(
        'kazsocial-slot:' || p_tenant || ':' || p_post_key, 0));
    if kazsocial_effect_may_land(
        p_tenant, p_account, split_part(p_idempotency_key, ':', 2), p_idempotency_key
    ) is not null then
        return false;
    end if;

    -- The same message answered on another connection of the account.
    if kazsocial_flows_may_land_elsewhere(
        p_tenant, kazsocial_uuid_or_null(split_part(p_idempotency_key, ':', 2))
    ) then
        raise exception using errcode = 'unique_violation',
            constraint = 'flow_answers_message_idx',
            message = 'an attempt on another connection may still land';
    end if;

    unread := kazsocial_unread_effect(p_tenant, p_idempotency_key);
    if unread is not null then
        insert into flow_answers (id, tenant_id, account_id, post_key, effect_id)
            values (p_answer, p_tenant, p_account, p_post_key, unread)
            on conflict (tenant_id, account_id, post_key) do update
                set effect_id = excluded.effect_id
                where flow_answers.effect_id is null or flow_answers.effect_id = unread
            returning id into got;
        if got is null then
            return false;
        end if;
        perform kazsocial_rerun_unread_effect(
            p_tenant, unread, p_digest, p_actor_kind, p_actor_id);
        return true;
    end if;

    insert into flow_answers (id, tenant_id, account_id, post_key, effect_id)
        values (p_answer, p_tenant, p_account, p_post_key, p_effect)
        on conflict (tenant_id, account_id, post_key) do nothing
        returning id into got;

    if got is null then
        select effect_id into existing from flow_answers
            where tenant_id = p_tenant and account_id = p_account and post_key = p_post_key
            for update;
        if existing is not null then
            return false;
        end if;
        update flow_answers set effect_id = p_effect
            where tenant_id = p_tenant and account_id = p_account and post_key = p_post_key
              and effect_id is null
            returning id into got;
        if got is null then
            return false;
        end if;
    end if;

    insert into effect_journal (
        id, tenant_id, workspace_id, kind, target, idempotency_key, request_digest,
        status, summary, actor_kind, actor_id, started_at
    ) values (
        p_effect, p_tenant, p_workspace, p_kind, p_target, p_idempotency_key, p_digest,
        'running', p_summary, p_actor_kind, p_actor_id, now()
    )
    on conflict (tenant_id, idempotency_key) do nothing
    returning id into got;

    if got is null then
        delete from flow_answers
            where tenant_id = p_tenant and id = p_answer and effect_id = p_effect;
        update flow_answers set effect_id = null
            where tenant_id = p_tenant and account_id = p_account and post_key = p_post_key
              and effect_id = p_effect;
        return false;
    end if;
    return true;
end;
$$;
