-- 0007_claim_unread: a delivery that stopped on a failed read is claimed again.
--
-- The row is the one effect 0008 describes: refused, never finished, detail
-- 'could-not-tell:'. The same key keeps its row: it runs again under the new
-- digest, its attempt count rises, and the slot names it. Every other stored
-- outcome is returned as before, and nothing else is claimed twice.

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
