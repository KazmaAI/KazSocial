-- 0009_route_state: the organisation a key routes to, and whether it is active.
--
-- What people withdraw (a request to stop, a deletion, a block) still reaches a
-- suspended organisation, so its webhook address has to be found. One statement
-- answers both, so that a suspension or a resumption between two reads cannot
-- hide the address. The same one row is read the same way as
-- kazsocial_route_tenant. Another status answers nothing.

create function kazsocial_route_state(
    p_kind text, p_key text, out o_tenant uuid, out o_active boolean)
    language plpgsql
    volatile
    security definer
    set search_path = public, pg_temp
    as $$
declare
    v_bound text := nullif(current_setting('kazsocial.tenant_id', true), '');
begin
    if v_bound is null then
        perform set_config('kazsocial.tenant_id', '00000000-0000-0000-0000-000000000000', true);
    end if;
    perform set_config('kazsocial.route_kind', p_kind, true),
            set_config('kazsocial.route_key', p_key, true);
    select r.tenant_id, t.status = 'active' into o_tenant, o_active from tenant_routes r
        join tenants t on t.id = r.tenant_id
        where r.kind = p_kind and r.key = p_key and t.status in ('active', 'suspended');
    perform set_config('kazsocial.route_kind', '', true),
            set_config('kazsocial.route_key', '', true);
    if v_bound is null then
        perform set_config('kazsocial.tenant_id', '', true);
    end if;
end;
$$;
