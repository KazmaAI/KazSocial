-- 0003_approval_completion_retry: a completion with no waiting run is retried, then failed.
--
-- The event used to be dispatched even when nothing was waiting for it, so an
-- approval that arrived before its run was silently dropped. The lease now
-- counts attempts: a completion stays pending and is tried again, and after
-- p_max attempts it is recorded as failed with the reason. It is never
-- silently dropped. A second worker still skips a leased row.

drop function kazsocial_lease_approval_completion(uuid);

create function kazsocial_lease_approval_completion(p_tenant uuid, p_max integer default 10)
    returns table (id uuid, aggregate_id text, payload jsonb)
    language plpgsql
    as $$
declare
    v_event uuid;
    v_tries integer;
begin
    select pending.id, pending.attempts into v_event, v_tries
    from domain_events as pending
    where pending.tenant_id = p_tenant
      and pending.status = 'pending'
      and pending.event_type in ('approvals.decided', 'approvals.expired')
      and pending.aggregate_type = 'approval_request'
      and (pending.next_attempt_at is null or pending.next_attempt_at <= now())
    order by pending.seq
    for update skip locked
    limit 1;
    if v_event is null then
        return;
    end if;
    if v_tries + 1 >= p_max then
        update domain_events as event
            set status = 'failed',
                attempts = v_tries + 1,
                last_error_code = 'no waiting run for the approval',
                next_attempt_at = null
            where event.id = v_event;
        return;
    end if;
    return query
    update domain_events as event
        set attempts = event.attempts + 1,
            next_attempt_at = now() + interval '2 minutes'
        where event.id = v_event
        returning event.id, event.aggregate_id, event.payload;
end;
$$;
