-- 0008_route_of_address: an organisation's own route, asked and removed inside
-- the transaction that changes what uses it. Row security binds both.

create function kazsocial_tenant_route_exists(p_tenant uuid, p_kind text, p_key text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from tenant_routes
        where tenant_id = p_tenant and kind = p_kind and key = p_key);
$$;

create function kazsocial_drop_tenant_route(p_tenant uuid, p_kind text, p_key text)
    returns void
    language sql
    as $$
    delete from tenant_routes where tenant_id = p_tenant and kind = p_kind and key = p_key;
$$;
