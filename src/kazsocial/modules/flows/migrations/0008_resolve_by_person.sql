-- 0008_resolve_by_person: a member records what they found about an unknown send.
--
-- Only an effect that is unknown, and that this module has stopped asking
-- about, and only by an active member who holds effect.resolve where the send
-- was made. The effect, publication, run and approval are settled together, as
-- a network's answer settles them, and the finding is audited in the same
-- transaction. Nothing here sends. "It was not sent" ends that attempt: the run
-- is refused and the approval is not used again. The row is locked first, so of
-- two people at once one records and the other is refused.

create or replace function kazsocial_resolve_by_person(
    p_tenant uuid, p_effect uuid, p_member uuid, p_happened boolean, p_note text, p_trace text)
    returns setof effect_journal
    language plpgsql
    as $$
declare
    v_row effect_journal;
    v_account uuid;
    v_status text := case when p_happened then 'reconciled_done' else 'reconciled_absent' end;
    v_interactions uuid[];
    v_interaction uuid;
begin
    select * into v_row from kazsocial_lock_effect(p_tenant, p_effect);
    if v_row.id is null then
        raise exception 'The effect is not stored. الإجراء غير مسجّل.'
            using errcode = 'no_data_found';
    end if;
    v_account := v_row.target::uuid;
    if not kazsocial_member_may(
        p_tenant, p_member, 'effect.resolve', v_row.workspace_id, v_account, null
    ) then
        raise exception 'This member may not record this finding. لا يحق لهذا العضو تسجيل هذه النتيجة.'
            using errcode = 'insufficient_privilege';
    end if;
    if p_happened is null or btrim(coalesce(p_note, '')) = '' then
        raise exception 'A finding needs a reason. النتيجة تحتاج إلى سبب.'
            using errcode = 'check_violation';
    end if;
    if v_row.status <> 'unknown' then
        raise exception 'Only an unknown send can be decided. لا يُحسم إلا إرسال مجهول النتيجة.'
            using errcode = 'check_violation';
    end if;
    if not exists (
        select 1 from flow_reconciliations
            where tenant_id = p_tenant and effect_id = p_effect and ended_at is not null
    ) then
        raise exception 'The network is still being asked about this send. ما زالت الشبكة تُسأل عن هذا الإرسال.'
            using errcode = 'check_violation';
    end if;

    -- Read first: an absent send releases its slot, and the run with it.
    select array_agg(run.interaction_id) into v_interactions
        from flow_runs run
        join flow_answers answer on answer.id = run.answer_id
        where answer.tenant_id = p_tenant and answer.effect_id = p_effect;

    perform kazsocial_apply_reconciliation(
        p_tenant, p_effect, v_account, kazsocial_account_network(p_tenant, v_account),
        v_status, null,
        'A person recorded this outcome. سجّل شخص هذه النتيجة.',
        'person:' || p_member::text, null
    );
    perform kazsocial_record_due_executions(p_tenant);
    foreach v_interaction in array coalesce(v_interactions, '{}') loop
        if v_interaction is not null then
            perform kazsocial_release_interaction_text(p_tenant, v_interaction);
        end if;
    end loop;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_member, v_row.workspace_id, 'effect.resolved_by_person',
        'effect', p_effect::text,
        jsonb_build_object(
            'old_status', v_row.status, 'new_status', v_status, 'reason', btrim(p_note)),
        p_trace
    );
    return query select * from kazsocial_lock_effect(p_tenant, p_effect);
end;
$$;
