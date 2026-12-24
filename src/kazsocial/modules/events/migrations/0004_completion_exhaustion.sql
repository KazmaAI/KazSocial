-- 0004_completion_exhaustion: the last attempt is the worker's to close.
--
-- The lease used to mark the event failed itself and return nothing, so the
-- flow never learned that its waiting run would not be released. It now
-- returns the row with attempts and exhausted: on the last attempt the worker
-- ends the waiting run, releases its slot by its owner, and then records the
-- event failed. A crash in between leaves the event pending, and the next
-- pass leases it again as exhausted.

drop function kazsocial_lease_approval_completion(uuid, integer);

create function kazsocial_lease_approval_completion(p_tenant uuid, p_max integer default 10)
    returns table (id uuid, aggregate_id text, payload jsonb, attempts integer, exhausted boolean)
    language plpgsql
    as $$
declare
    v_event uuid;
begin
    select pending.id into v_event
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
    return query
    update domain_events as event
        set attempts = event.attempts + 1,
            next_attempt_at = now() + interval '2 minutes'
        where event.id = v_event
        returning event.id, event.aggregate_id, event.payload, event.attempts,
            event.attempts >= p_max;
end;
$$;

create function kazsocial_fail_approval_completion(p_id uuid, p_code text)
    returns void
    language sql
    as $$
    update domain_events
        set status = 'failed',
            last_error_code = p_code,
            next_attempt_at = null
        where id = p_id and status = 'pending';
$$;
