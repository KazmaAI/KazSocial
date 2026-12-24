-- 0003_reconcile_effect: one check moves the publication and the run with the effect.
--
-- The network comes from kazsocial_account_network. The journal move is
-- kazsocial_reconcile_effect, which reports whether this transaction changed the
-- row. Only that change updates the publication and the run. A second check
-- keeps the first outcome. Absence releases the answer slot here. A deleted
-- publication stays deleted.

create function kazsocial_apply_reconciliation(
    p_tenant uuid,
    p_effect uuid,
    p_account uuid,
    p_network text,
    p_status text,
    p_external text,
    p_detail text,
    p_checked_by text,
    p_post_key text
) returns setof effect_journal
language plpgsql
as $$
declare
    v_network text;
    v_row effect_journal;
    v_pub text;
    v_run text;
begin
    v_network := kazsocial_account_network(p_tenant, p_account);
    if v_network is distinct from p_network then
        raise exception 'This effect belongs to another network. هذا الإجراء يخص شبكة أخرى.'
            using errcode = 'check_violation';
    end if;

    select * into v_row from kazsocial_reconcile_effect(
        p_tenant, p_effect, p_account, p_status, p_external, p_detail, p_checked_by
    );
    if current_setting('kazsocial.reconcile_changed', true) is distinct from 't' then
        return next v_row;
        return;
    end if;

    v_pub := case p_status
        when 'reconciled_done' then 'published'
        when 'reconciled_absent' then 'failed'
        else 'outcome_unknown'
    end;
    v_run := case p_status
        when 'reconciled_done' then 'done'
        when 'reconciled_absent' then 'refused'
        else 'unknown'
    end;

    update conv_publications
        set state = v_pub,
            external_id = coalesce(p_external, external_id),
            detail = p_detail,
            published_at = case
                when v_pub = 'published' then coalesce(published_at, now())
                else published_at
            end
        where tenant_id = p_tenant and effect_id = p_effect and account_id = p_account
          and state <> 'deleted';

    update flow_runs as run
        set status = v_run
        from flow_answers as answer
        where answer.tenant_id = p_tenant and answer.effect_id = p_effect
          and answer.account_id = p_account
          and run.tenant_id = p_tenant and run.answer_id = answer.id
          and run.account_id = p_account;

    if p_post_key is not null and p_post_key <> '' then
        update flow_runs as run
            set status = v_run
            from flow_answers as answer
            where answer.tenant_id = p_tenant and answer.account_id = p_account
              and answer.post_key = p_post_key
              and run.tenant_id = p_tenant and run.answer_id = answer.id
              and run.account_id = p_account;
    end if;

    if p_status = 'reconciled_absent' then
        update flow_runs
            set answer_id = null
            where tenant_id = p_tenant and account_id = p_account
              and status in ('refused', 'failed')
              and answer_id in (
                  select id from flow_answers
                  where tenant_id = p_tenant and account_id = p_account
                    and (
                        effect_id = p_effect
                        or (
                            p_post_key is not null and p_post_key <> ''
                            and post_key = p_post_key
                        )
                    )
              );
        delete from flow_answers as answer
            where answer.tenant_id = p_tenant and answer.account_id = p_account
              and (
                  answer.effect_id = p_effect
                  or (
                      p_post_key is not null and p_post_key <> ''
                      and answer.post_key = p_post_key
                  )
              )
              and not exists (
                  select 1 from flow_runs as held
                  where held.answer_id = answer.id
                    and held.status not in ('refused', 'failed')
              );
    end if;

    return next v_row;
end;
$$;
