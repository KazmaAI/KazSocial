-- 0022_votes_of_this_membership: a vote belongs to the membership that gave it.
--
-- A removed member who is added again comes back holding nothing, under the
-- same id. So a vote, or the right lent for one, counts only when it was given
-- in the membership its member holds now (tenancy 0009). Votes are kept.

create or replace function kazsocial_matching_approvals(p_tenant uuid, p_request uuid)
    returns integer
    language sql
    stable
    as $$
    select count(distinct d.decided_by)::integer
    from approval_decisions d
    join approval_requests r
      on r.tenant_id = d.tenant_id and r.id = d.request_id
    left join approval_policies p
      on p.tenant_id = r.tenant_id and p.id = r.policy_id
    where d.tenant_id = p_tenant
      and d.request_id = p_request
      and d.decision in ('approve', 'edit_and_approve')
      and kazsocial_member_active_since(p_tenant, d.decided_by, d.decided_at)
      and (d.delegated_from is null
           or kazsocial_member_active_since(p_tenant, d.delegated_from, d.decided_at))
      and kazsocial_decision_matches(p_tenant, p_request, d.id)
      and kazsocial_member_meets_required_roles(
          p_tenant, d.decided_by, d.delegated_from, p_request)
      and (
          not coalesce(p.second_approver, false)
          or r.draft_id is null
          or kazsocial_draft_author(r.tenant_id, r.draft_id) is null
          or (
              d.decided_by is distinct from kazsocial_draft_author(r.tenant_id, r.draft_id)
              and (d.delegated_from is null
                   or d.delegated_from is distinct from
                      kazsocial_draft_author(r.tenant_id, r.draft_id))
          )
      );
$$;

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
                        and (not kazsocial_member_active_since(r.tenant_id, d.decided_by, d.decided_at)
                             or (d.delegated_from is not null
                                 and not kazsocial_member_active_since(
                                     r.tenant_id, d.delegated_from, d.decided_at)))
                  ))
          )
    );
$$;
