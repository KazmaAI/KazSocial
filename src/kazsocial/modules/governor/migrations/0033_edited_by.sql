-- 0033_edited_by: under a second approver, a member who wrote words into a
-- draft is its author too, so an edit is never approved by the one who made it.

create function kazsocial_draft_wrote(p_tenant uuid, p_draft uuid, p_member uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_draft_versions
        where tenant_id = p_tenant and draft_id = p_draft
          and written_by = p_member and not by_agent
    )
$$;

create or replace function kazsocial_approval_block(p_tenant uuid, p_member uuid, p_request uuid)
    returns text
    language plpgsql
    stable
    as $$
declare
    ws uuid;
    draft uuid;
    policy uuid;
    req_status text;
    req_expires timestamptz;
    requester uuid;
    account uuid;
    org_unit uuid;
    author uuid;
    second boolean := false;
    own_right boolean;
    lender uuid;
begin
    select workspace_id, draft_id, policy_id, status, expires_at, requested_by
        into ws, draft, policy, req_status, req_expires, requester
    from approval_requests
    where tenant_id = p_tenant and id = p_request;
    if not found then
        return 'the request is closed';
    end if;
    if not kazsocial_member_active(p_tenant, p_member) then
        return 'the member is not active';
    end if;
    if requester = p_member then
        return 'the member may not approve their own request';
    end if;
    if policy is not null then
        select p.account_id, p.second_approver into account, second
        from approval_policies p
        where p.tenant_id = p_tenant and p.id = policy;
    end if;
    if draft is not null then
        author := kazsocial_draft_author(p_tenant, draft);
        account := kazsocial_draft_account(p_tenant, draft);
    end if;
    if coalesce(second, false)
        and (author = p_member or kazsocial_draft_wrote(p_tenant, draft, p_member))
    then
        return 'the member may not approve their own request';
    end if;
    org_unit := kazsocial_workspace_org_unit(p_tenant, ws);
    own_right := kazsocial_member_may(p_tenant, p_member, 'approval.decide', ws, account, org_unit)
        or kazsocial_member_may(
            p_tenant, p_member, 'approval.edit_and_approve', ws, account, org_unit);
    lender := kazsocial_approval_lender(
        p_tenant, p_member, ws, account, org_unit, requester, author, coalesce(second, false));
    if not own_right and coalesce(second, false)
        and kazsocial_draft_wrote(p_tenant, draft, lender)
    then
        return 'the member may not approve their own request';
    end if;
    if not own_right and lender is null then
        if exists (
            select 1
            from delegations d
            where d.tenant_id = p_tenant
              and d.to_member_id = p_member
              and d.role_id is not null
              and d.revoked_at is null
              and d.starts_at <= now()
              and now() < d.ends_at
              and (d.workspace_id is null or d.workspace_id = ws)
              and kazsocial_member_holds_role(
                  d.tenant_id, d.from_member_id, d.role_id, ws, account, org_unit)
              and (kazsocial_role_may(d.tenant_id, d.role_id, 'approval.decide')
                   or kazsocial_role_may(d.tenant_id, d.role_id, 'approval.edit_and_approve'))
              and (d.from_member_id = requester
                   or (coalesce(second, false) and d.from_member_id = author))
        ) then
            return 'the member may not approve their own request';
        end if;
        return 'the member may not approve';
    end if;
    if req_status <> 'pending' then
        return 'the request is closed';
    end if;
    if req_expires is not null and req_expires <= now() then
        return 'the request has expired';
    end if;
    return null;
end;
$$;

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
      and not (
          coalesce(p.second_approver, false)
          and (kazsocial_draft_wrote(r.tenant_id, r.draft_id, d.decided_by)
               or kazsocial_draft_wrote(r.tenant_id, r.draft_id, d.delegated_from))
      )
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
