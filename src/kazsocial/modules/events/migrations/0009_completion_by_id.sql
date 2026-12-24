-- 0009_completion_by_id: the due approval completions, and the lease of one.
--
-- The worker runs completions of different accounts at once, and one account's
-- in order. So it first lists what is due, oldest first, then leases the one it
-- is about to run: an event waiting behind another is not leased, so no lease
-- runs out in a queue and no attempt is counted for it.

create function kazsocial_due_approval_completions(p_tenant uuid)
    returns table (id uuid, subject_id text)
    language sql
    stable
    as $$
    select pending.id, pending.payload->>'subject_id'
    from domain_events as pending
    where pending.tenant_id = p_tenant
      and pending.status = 'pending'
      and pending.event_type in ('approvals.decided', 'approvals.expired')
      and pending.aggregate_type = 'approval_request'
      and (pending.next_attempt_at is null or pending.next_attempt_at <= now())
    order by pending.seq
    limit 1000;
$$;

-- kazsocial_lease_approval_completion for one named event. No row when it is no
-- longer due or another worker holds it.
create function kazsocial_lease_completion_of(p_tenant uuid, p_event uuid, p_max integer default 10)
    returns table (id uuid, aggregate_id text, payload jsonb, attempts integer, exhausted boolean)
    language plpgsql
    as $$
declare
    v_event uuid;
begin
    select pending.id into v_event
    from domain_events as pending
    where pending.tenant_id = p_tenant
      and pending.id = p_event
      and pending.status = 'pending'
      and pending.event_type in ('approvals.decided', 'approvals.expired')
      and pending.aggregate_type = 'approval_request'
      and (pending.next_attempt_at is null or pending.next_attempt_at <= now())
    for update skip locked;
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
