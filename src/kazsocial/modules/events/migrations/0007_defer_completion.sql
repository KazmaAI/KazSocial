-- 0007_defer_completion: a completion that could not be read is not counted.
--
-- The lease counts an attempt and the last attempt ends the waiting run. A
-- read that failed decided nothing, so its attempt is taken back: the event
-- stays pending and is tried again shortly. Only the holder of the lease
-- calls this.

create function kazsocial_defer_approval_completion(p_id uuid)
    returns void
    language sql
    as $$
    update domain_events
        set attempts = greatest(attempts - 1, 0),
            next_attempt_at = now() + interval '30 seconds'
        where id = p_id and status = 'pending';
$$;
