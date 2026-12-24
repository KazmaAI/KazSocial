-- 0006_append_event: one outbox event written inside the caller's transaction.
--
-- For a module that changes state in SQL and must not write this table itself.

create function kazsocial_append_event(
    p_tenant uuid, p_id uuid, p_type text, p_aggregate_type text, p_aggregate_id text,
    p_payload jsonb
) returns void
    language sql
    as $$
    insert into domain_events (
        id, tenant_id, event_type, aggregate_type, aggregate_id, actor_kind, payload
    ) values (
        p_id, p_tenant, p_type, p_aggregate_type, p_aggregate_id, 'system', p_payload
    );
$$;
