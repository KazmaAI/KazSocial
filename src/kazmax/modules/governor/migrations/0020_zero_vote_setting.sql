-- 0020_zero_vote_setting: an approval no person gave counts only while the
-- organisation still says none.
--
-- 0017 asks when the request is opened. The setting may change before the send,
-- so it is asked again wherever the request is asked whether it permits: when an
-- existing request is accepted, when it is claimed (0014's guard) and after a
-- claim. Only the exact value none is that answer. Unset or another value never
-- permits, and a failed read raises.

-- The action is the request's own, or its policy's for a row stored without one,
-- as 0017 reads it at the insert.
create function kazmax_zero_vote_stands(p_tenant uuid, p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select coalesce((
        select kazmax_tenant_setting_text(
                   r.tenant_id,
                   case kazmax_action_visibility(coalesce(nullif(r.action, ''), p.action))
                       when 'public' then 'governor.public_approval'
                       when 'private' then 'governor.private_approval'
                   end
               ) = 'none'
        from approval_requests r
        left join approval_policies p
          on p.tenant_id = r.tenant_id and p.id = r.policy_id
        where r.tenant_id = p_tenant and r.id = p_request
    ), false);
$$;

create or replace function kazmax_request_permits(p_tenant uuid, p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from approval_requests r
        where r.tenant_id = p_tenant
          and r.id = p_request
          and r.status = 'approved'
          and r.executed_at is null
          and (r.required_approvals > 0
               or kazmax_zero_vote_stands(r.tenant_id, r.id))
          and kazmax_request_text_live(p_tenant, p_request)
          and kazmax_request_outcome(p_tenant, p_request) = 'approved'
    );
$$;

-- An approved, unsent request that no longer counts is ended with a reason: a
-- voter left (0019), or the setting that let it need no person changed.
create or replace function kazmax_approval_lapsed(p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from approval_requests r
        where r.id = p_request
          and r.status = 'approved'
          and r.executed_at is null
          and (
              (r.required_approvals = 0
               and not kazmax_zero_vote_stands(r.tenant_id, r.id))
              or (r.required_approvals > 0
                  and kazmax_matching_approvals(r.tenant_id, r.id) < r.required_approvals
                  and exists (
                      select 1 from approval_decisions d
                      where d.tenant_id = r.tenant_id and d.request_id = r.id
                        and d.decision in ('approve', 'edit_and_approve')
                        and (not kazmax_member_active(r.tenant_id, d.decided_by)
                             or (d.delegated_from is not null
                                 and not kazmax_member_active(r.tenant_id, d.delegated_from)))
                  ))
          )
    );
$$;
