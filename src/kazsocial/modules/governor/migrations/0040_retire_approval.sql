-- 0040_retire_approval: a send that ended without going leaves no approval
-- behind for a later submission to take up.
create function kazsocial_retire_approval(p_request uuid) returns void
    language sql
    as $$
    update approval_requests set status = 'superseded'
        where id = p_request and status in ('pending', 'approved') and claimed_at is null
$$;
