-- 0010_approval_completion: leaving pending is an event in that same transaction.
--
-- The tally, a new draft version and an expiry each change the request
-- inside the database. The waiting flow is not in that statement. One event
-- is. The unique index in the events module keeps one row per status.
-- A second insert of that status does nothing.

create function kazsocial_record_approval_completion()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP <> 'UPDATE' or NEW.status is not distinct from OLD.status then
        return NEW;
    end if;
    if NEW.status not in (
        'approved', 'rejected', 'changes_requested', 'expired',
        'superseded', 'cancelled', 'escalated'
    ) then
        return NEW;
    end if;
    insert into domain_events (
        id, tenant_id, event_type, workspace_id, aggregate_type, aggregate_id,
        actor_kind, payload)
    select gen_random_uuid(), NEW.tenant_id,
        case when NEW.status = 'expired' then 'approvals.expired'
             else 'approvals.decided' end,
        NEW.workspace_id, 'approval_request', NEW.id::text, 'system',
        jsonb_build_object(
            'status', NEW.status,
            'subject_id', NEW.subject_id,
            'draft_id', NEW.draft_id,
            'draft_version', NEW.draft_version)
    on conflict do nothing;
    return NEW;
end;
$$;

drop trigger if exists approval_requests_completion on approval_requests;
create trigger approval_requests_completion
    after update of status on approval_requests
    for each row execute function kazsocial_record_approval_completion();

-- Pending requests whose time has passed become expired. The completion
-- trigger records the event. A request that is already decided is left.
create function kazsocial_expire_due_approvals(p_tenant uuid)
    returns integer
    language plpgsql
    as $$
declare
    closed integer;
begin
    update approval_requests
        set status = 'expired'
        where tenant_id = p_tenant
          and status = 'pending'
          and executed_at is null
          and expires_at is not null
          and expires_at <= now();
    get diagnostics closed = row_count;
    return closed;
end;
$$;

create function kazsocial_approval_is_executed(p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select coalesce(
        (select executed_at is not null from approval_requests where id = p_request),
        false);
$$;

create function kazsocial_latest_allow(p_request uuid)
    returns uuid
    language sql
    stable
    as $$
    select id from governor_decisions
    where approval_request_id = p_request and outcome = 'allow'
    order by decided_at desc
    limit 1;
$$;
