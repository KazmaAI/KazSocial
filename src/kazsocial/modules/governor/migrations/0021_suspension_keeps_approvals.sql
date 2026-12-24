-- 0021_suspension_keeps_approvals: a suspended organisation's approvals wait.
--
-- A suspension makes every member inactive (tenancy 0006), so no vote counts
-- and nothing is permitted while it lasts. That is not a voter leaving: the
-- approval is not ended, and is judged again when the organisation resumes. A
-- member who was removed or suspended themselves still ends it then.

create or replace function kazsocial_approval_lapsed(p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from approval_requests r
        where r.id = p_request
          and r.status = 'approved'
          and r.executed_at is null
          and kazsocial_tenant_active(r.tenant_id)
          and (
              (r.required_approvals = 0
               and not kazsocial_zero_vote_stands(r.tenant_id, r.id))
              or (r.required_approvals > 0
                  and kazsocial_matching_approvals(r.tenant_id, r.id) < r.required_approvals
                  and exists (
                      select 1 from approval_decisions d
                      where d.tenant_id = r.tenant_id and d.request_id = r.id
                        and d.decision in ('approve', 'edit_and_approve')
                        and (not kazsocial_member_active(r.tenant_id, d.decided_by)
                             or (d.delegated_from is not null
                                 and not kazsocial_member_active(r.tenant_id, d.delegated_from)))
                  ))
          )
    );
$$;
