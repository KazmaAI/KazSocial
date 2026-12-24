-- 0002_setting_text: other modules read one setting without selecting the table.

create function kazsocial_tenant_setting_text(p_tenant uuid, p_key text)
    returns text
    language sql
    stable
    as $$
    select case
        when jsonb_typeof(value) = 'string' then value #>> '{}'
        else null
    end
    from tenant_settings
    where tenant_id = p_tenant and key = p_key;
$$;

create function kazsocial_tenant_settings_json(p_tenant uuid)
    returns jsonb
    language sql
    stable
    as $$
    select coalesce(
        jsonb_agg(jsonb_build_object('key', key, 'value', value) order by key),
        '[]'::jsonb)
    from tenant_settings
    where tenant_id = p_tenant;
$$;
