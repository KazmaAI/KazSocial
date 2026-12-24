-- 0016_claim_waits_for_others: no send takes the answer while another may land.
--
-- The slot is released by an absent answer and by an edit of the message, also
-- while a send is still on its way, and another draft has a journal key of its
-- own. So the claim asks the journal about every attempt at this interaction
-- (effects 0013). Every other rule of 0007 is kept.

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
        'kazsocial-slot:' || p_tenant || ':' || p_account || ':' || p_post_key, 0));
    if kazsocial_effect_may_land(
        p_tenant, p_account, split_part(p_idempotency_key, ':', 2), p_idempotency_key
    ) is not null then
        return false;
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
