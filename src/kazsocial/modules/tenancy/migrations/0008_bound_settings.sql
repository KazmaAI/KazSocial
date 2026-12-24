-- 0008_bound_settings: reading an organisation's settings binds it first, so
-- the database's owner may read them without being a superuser.

create or replace function kazsocial_tenant_settings_json(p_tenant uuid)
    returns jsonb
    language plpgsql
    stable
    as $$
begin
    perform kazsocial_bind_organisation(p_tenant);
    return (
        select coalesce(
            jsonb_agg(jsonb_build_object('key', key, 'value', value) order by key),
            '[]'::jsonb)
        from tenant_settings
        where tenant_id = p_tenant);
end;
$$;
