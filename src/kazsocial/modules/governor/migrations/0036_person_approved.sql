-- 0036_person_approved: whether a person's vote stands behind a decision, for
-- exactly this version of this draft. A request a policy approved with no vote
-- is not one. Whether the request still permits is kazsocial_approval_stops'.

create function kazsocial_person_approved(
    p_tenant uuid, p_decision uuid, p_draft uuid, p_version integer)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from governor_decisions d
        join approval_requests r
          on r.tenant_id = d.tenant_id and r.id = d.approval_request_id
        where d.tenant_id = p_tenant and d.id = p_decision
          and r.required_approvals > 0
          and r.draft_id = p_draft and r.draft_version = p_version
    );
$$;
