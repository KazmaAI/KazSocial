-- 0006_tenant_routes_isolation: an organisation reaches only its own routes.
--
-- tenant_routes carries tenant_id and had no row security, so the runtime's role
-- read every organisation's route digests and could change or delete another's
-- route. It now has the policy every tenant table has, enabled and forced.
--
-- One question is asked before an organisation is bound: where does this key
-- route. kazsocial_route_tenant answers it as the owner, and forced row security
-- binds the owner too. So the owner, and only the owner, has one more policy:
-- it reads the single row whose kind and key the function has named. Another
-- role that sets the same names opens nothing, and the owner outside the
-- function has named none.

alter table tenant_routes enable row level security;
alter table tenant_routes force row level security;
create policy tenant_routes_tenant on tenant_routes using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
create policy tenant_routes_lookup on tenant_routes for select to current_user
    using (kind = current_setting('kazsocial.route_kind', true)
           and key = current_setting('kazsocial.route_key', true));

-- The id of the active organisation a key routes to, or null. It lists nothing.
-- The tenant policy is evaluated beside the lookup's, so an unbound caller is
-- bound to the nil id, which is no organisation's, while the one row is read.
-- Every setting is put back before the answer leaves. An error undoes them with
-- its transaction.
create function kazsocial_route_tenant(p_kind text, p_key text)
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
        where r.kind = p_kind and r.key = p_key and kazsocial_tenant_active(r.tenant_id);
    perform set_config('kazsocial.route_kind', '', true),
            set_config('kazsocial.route_key', '', true);
    if v_bound is null then
        perform set_config('kazsocial.tenant_id', '', true);
    end if;
    return v_found;
end;
$$;
