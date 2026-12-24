-- 0009_suspended_route: the organisation a key routes to while it is suspended.
--
-- What people withdraw (a request to stop, a deletion, a block) still reaches a
-- suspended organisation, so its webhook address has to be found. The same one
-- row is read the same way as kazsocial_route_tenant, and only a suspended
-- organisation is answered.

create function kazsocial_route_suspended(p_kind text, p_key text)
    returns uuid
    language plpgsql
    volatile
    security definer
    set search_path = public, pg_temp
    as $$
declare
    v_bound text := nullif(current_setting('kazsocial.tenant_id', true), '');
    v_found uuid;
begin
    if v_bound is null then
        perform set_config('kazsocial.tenant_id', '00000000-0000-0000-0000-000000000000', true);
    end if;
    perform set_config('kazsocial.route_kind', p_kind, true),
            set_config('kazsocial.route_key', p_key, true);
    select r.tenant_id into v_found from tenant_routes r
        join tenants t on t.id = r.tenant_id
        where r.kind = p_kind and r.key = p_key and t.status = 'suspended';
    perform set_config('kazsocial.route_kind', '', true),
            set_config('kazsocial.route_key', '', true);
    if v_bound is null then
        perform set_config('kazsocial.tenant_id', '', true);
    end if;
    return v_found;
end;
$$;
