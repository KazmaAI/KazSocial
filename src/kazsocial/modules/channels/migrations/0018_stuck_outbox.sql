-- How many chat messages have waited to be sent since before a time.
create function kazsocial_stuck_outbox(p_tenant uuid, p_before timestamptz) returns bigint
    language sql stable
    as $$
    select count(*) from channel_outbox
    where tenant_id = p_tenant and status in ('pending', 'sending') and created_at < p_before
$$;
