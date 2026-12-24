-- 0010_attempt_lease: a delivery lease belongs to the current attempt.
--
-- A retry starts a new attempt and a new started_at, and the sender renews it
-- while it works. Both checks for an abandoned send read it. created_at stays
-- the first attempt's, which bounds how long a send may be deferred. A row
-- that never started reads created_at.

create or replace function kazsocial_reconcile_effect(
    p_tenant uuid,
    p_effect uuid,
    p_account uuid,
    p_status text,
    p_external text,
    p_detail text,
    p_checked_by text
) returns setof effect_journal
language plpgsql
as $$
declare
    v_status text;
    v_target text;
    v_started timestamptz;
    v_count integer;
begin
    select status, target, coalesce(started_at, created_at)
        into v_status, v_target, v_started
        from effect_journal
        where tenant_id = p_tenant and id = p_effect
        for update;
    if not found then
        raise exception 'The effect is not stored. الإجراء غير مسجّل.'
            using errcode = 'no_data_found';
    end if;
    if v_target is distinct from p_account::text then
        raise exception 'This effect belongs to another account. هذا الإجراء يخص حسابا آخر.'
            using errcode = 'check_violation';
    end if;
    -- clock_timestamp: a renewal may commit after this transaction began.
    if v_status in ('pending', 'running')
       and v_started > clock_timestamp() - interval '60 seconds' then
        perform set_config('kazsocial.reconcile_changed', 'f', true);
        return query
            select * from effect_journal
            where tenant_id = p_tenant and id = p_effect;
        return;
    end if;
    if v_status not in ('pending', 'running', 'unknown')
       or p_status not in ('reconciled_done', 'reconciled_absent', 'unknown') then
        perform set_config('kazsocial.reconcile_changed', 'f', true);
        if p_status not in ('reconciled_done', 'reconciled_absent', 'unknown')
           and v_status in ('pending', 'running', 'unknown') then
            raise exception 'The reconciliation status is not one this journal records. حالة المصالحة غير معروفة.'
                using errcode = 'check_violation';
        end if;
        return query
            select * from effect_journal
            where tenant_id = p_tenant and id = p_effect;
        return;
    end if;

    update effect_journal
        set status = p_status,
            external_id = coalesce(p_external, external_id),
            detail = p_detail,
            reconciled_at = now(),
            reconciled_by = p_checked_by
        where tenant_id = p_tenant and id = p_effect
          and status in ('pending', 'running', 'unknown');
    get diagnostics v_count = row_count;
    perform set_config(
        'kazsocial.reconcile_changed', case when v_count > 0 then 't' else 'f' end, true
    );
    return query
        select * from effect_journal
        where tenant_id = p_tenant and id = p_effect;
end;
$$;

create or replace function kazsocial_unresolved_effects(p_tenant uuid)
    returns table (id uuid, ask_from timestamptz)
    language sql
    stable
    as $$
    select e.id,
        case when e.status = 'unknown' then e.created_at
             else coalesce(e.started_at, e.created_at) + interval '60 seconds' end
    from effect_journal e
    where e.tenant_id = p_tenant and e.status in ('pending', 'running', 'unknown');
$$;
