-- 0018_approval_expired: asked before an approved send that had to wait.
--
-- Only pending requests are expired by the clock. An approved one whose send
-- is still waiting after its time does not send.

create function kazsocial_approval_expired(p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from approval_requests
        where id = p_request and expires_at is not null and expires_at <= now()
    );
$$;
