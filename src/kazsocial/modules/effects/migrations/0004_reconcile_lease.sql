-- 0004_reconcile_lease: a live delivery is not reconciled from under its worker.
--
-- A pending or running row may be reconciled only after its delivery lease is
-- over (the same 60 seconds the service uses), or when it is already unknown.
-- The row lock still serialises this against a completion: a finish that
-- commits first leaves a finished row, and this check then changes nothing.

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
    v_created timestamptz;
    v_count integer;
begin
    select status, target, created_at into v_status, v_target, v_created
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
    if v_status in ('pending', 'running')
       and v_created > now() - interval '60 seconds' then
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
