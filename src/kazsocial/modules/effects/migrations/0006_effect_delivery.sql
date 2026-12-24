-- 0006_effect_delivery: what one journal key says, for the module that holds its record.
--
-- A higher module asks whether a send happened. It does not read the table.

create function kazsocial_effect_delivery(p_tenant uuid, p_key text)
    returns table (id uuid, kind text, target text, request_digest text, status text)
    language sql
    stable
    as $$
    select e.id, e.kind, e.target, e.request_digest, e.status
    from effect_journal e
    where e.tenant_id = p_tenant and e.idempotency_key = p_key;
$$;
