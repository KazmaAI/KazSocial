-- 0012_expiry_due: when the next pending approval expires.
--
-- The worker wakes for stored work, not only for a new message. It asks this
-- function instead of reading approval_requests itself.

create function kazsocial_next_approval_expiry(p_tenant uuid)
    returns timestamptz
    language sql
    stable
    as $$
    select min(expires_at)
    from approval_requests
    where tenant_id = p_tenant and status = 'pending' and expires_at is not null;
$$;
