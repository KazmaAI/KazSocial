-- 0036_approval_requested: a request that waits for a person is an event.
--
-- A request is opened by more than one path. The database writes the event in
-- the same transaction, so whoever may decide it can be told.

create function kazsocial_record_approval_requested()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.status <> 'pending' then
        return NEW;
    end if;
    insert into domain_events (
        id, tenant_id, event_type, workspace_id, aggregate_type, aggregate_id,
        actor_kind, payload)
    values (gen_random_uuid(), NEW.tenant_id, 'approvals.requested', NEW.workspace_id,
        'approval_request', NEW.id::text, 'system', '{}'::jsonb);
    return NEW;
end;
$$;

create trigger approval_requests_requested
    after insert on approval_requests
    for each row execute function kazsocial_record_approval_requested();
