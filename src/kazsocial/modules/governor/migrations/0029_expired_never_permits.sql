-- 0029_expired_never_permits: an approval that ran out permits nothing.
--
-- Only a pending request was expired by the clock, so an approved one whose
-- time had passed was still looked up, claimed and rechecked. The function
-- 0020 defines now refuses it, wherever it is asked. Recording that a message
-- left does not ask it (0014), and a lapsed request still ends with its own
-- reason (kazsocial_approval_lapsed).

create or replace function kazsocial_request_permits(p_tenant uuid, p_request uuid)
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
          and (r.expires_at is null or r.expires_at > now())
          and (r.required_approvals > 0
               or kazsocial_zero_vote_stands(r.tenant_id, r.id))
          and kazsocial_request_text_live(p_tenant, p_request)
          and kazsocial_request_outcome(p_tenant, p_request) = 'approved'
    );
$$;
