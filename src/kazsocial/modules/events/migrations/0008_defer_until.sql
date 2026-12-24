-- 0008_defer_until: a completion that was asked to wait.
--
-- A platform refused the approved send before anything left and named a time.
-- As kazsocial_defer_approval_completion, the lease's attempt is taken back; the
-- event is not leased again before that time.

create function kazsocial_defer_approval_completion_until(p_id uuid, p_until timestamptz)
    returns void
    language sql
    as $$
    update domain_events
        set attempts = greatest(attempts - 1, 0),
            next_attempt_at = greatest(p_until, now() + interval '1 second')
        where id = p_id and status = 'pending';
$$;
