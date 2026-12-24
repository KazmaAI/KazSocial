-- 0019_active_voters: only a member who is active now has a vote that counts.
--
-- Until now a voter's status was checked only when the policy named required
-- roles. The count, on top of 0004's definition, now asks for every vote, and
-- for the lender of a delegated right. A pending request is not approved by a
-- vote whose member has left, and an approved one no longer permits. A send
-- that left is still recorded: since 0014 that asks for the journal's done
-- effect, not for the request to permit.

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
      and kazsocial_member_active(p_tenant, d.decided_by)
      and (d.delegated_from is null
           or kazsocial_member_active(p_tenant, d.delegated_from))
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

-- An approved request, not yet sent, that no longer has enough votes because a
-- member whose vote it rests on is no longer active.
create function kazsocial_approval_lapsed(p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from approval_requests r
        where r.id = p_request
          and r.status = 'approved'
          and r.executed_at is null
          and r.required_approvals > 0
          and kazsocial_matching_approvals(r.tenant_id, r.id) < r.required_approvals
          and exists (
              select 1 from approval_decisions d
              where d.tenant_id = r.tenant_id and d.request_id = r.id
                and d.decision in ('approve', 'edit_and_approve')
                and (not kazsocial_member_active(r.tenant_id, d.decided_by)
                     or (d.delegated_from is not null
                         and not kazsocial_member_active(r.tenant_id, d.delegated_from)))
          )
    );
$$;

-- Close it: nothing will be sent under it, also if the member comes back.
create function kazsocial_close_lapsed_approval(p_request uuid)
    returns void
    language sql
    as $$
    update approval_requests set status = 'cancelled'
        where id = p_request and kazsocial_approval_lapsed(p_request);
$$;
