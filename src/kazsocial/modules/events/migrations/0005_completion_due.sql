-- 0005_completion_due: when the next approval completion is due.
--
-- The worker wakes for stored work, not only for a new message. It asks this
-- function instead of reading domain_events itself. A pending event with no
-- next attempt is due now.

create function kazsocial_next_approval_completion_at(p_tenant uuid)
    returns timestamptz
    language sql
    stable
    as $$
    select min(coalesce(next_attempt_at, now()))
    from domain_events
    where tenant_id = p_tenant
      and status = 'pending'
      and event_type in ('approvals.decided', 'approvals.expired')
      and aggregate_type = 'approval_request';
$$;
