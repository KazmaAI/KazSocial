-- 0002_approval_events: one completion event per request and status.
--
-- The governor inserts the event in the same transaction as the status
-- change. A second insert of that status does nothing. A worker leases one
-- pending event, and a second worker skips the leased row.

create unique index domain_events_approval_status_once
    on domain_events (tenant_id, aggregate_id, (payload->>'status'))
    where aggregate_type = 'approval_request'
      and event_type in ('approvals.decided', 'approvals.expired');

create function kazsocial_lease_approval_completion(p_tenant uuid)
    returns table (id uuid, aggregate_id text, payload jsonb)
    language plpgsql
    as $$
begin
    return query
    update domain_events as event
        set attempts = event.attempts + 1,
            next_attempt_at = now() + interval '2 minutes'
        where event.id = (
            select pending.id from domain_events as pending
            where pending.tenant_id = p_tenant
              and pending.status = 'pending'
              and pending.event_type in ('approvals.decided', 'approvals.expired')
              and pending.aggregate_type = 'approval_request'
              and (pending.next_attempt_at is null or pending.next_attempt_at <= now())
            order by pending.seq
            for update skip locked
            limit 1)
        returning event.id, event.aggregate_id, event.payload;
end;
$$;

create function kazsocial_dispatch_approval_completion(p_id uuid)
    returns void
    language plpgsql
    as $$
begin
    update domain_events
        set status = 'dispatched', dispatched_at = now()
        where id = p_id and status = 'pending';
end;
$$;
