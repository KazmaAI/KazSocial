-- 0003_change_key: rename a live API key, narrow or change its scopes, or move
-- its end date, under the same checks as making it.
create function kazsocial_change_api_key(
    p_tenant uuid, p_actor uuid, p_id uuid, p_name text, p_scopes text[],
    p_expires timestamptz, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_key api_keys%rowtype;
begin
    perform kazsocial_access_lock(p_tenant);
    select * into v_key from api_keys
        where tenant_id = p_tenant and id = p_id and revoked_at is null
          and (expires_at is null or expires_at > now()) for update;
    if not found then
        raise exception 'No such live key. لا يوجد مفتاح فعّال بهذا.' using errcode = 'KZ002';
    end if;
    if p_expires is null or p_expires <= now() then
        raise exception 'A key has an end date. للمفتاح تاريخ انتهاء.'
            using errcode = 'invalid_parameter_value';
    end if;
    perform kazsocial_require_key_maker(
        p_tenant, p_actor, v_key.kind, p_scopes, v_key.workspace_id, v_key.member_id, p_expires);
    update api_keys set name = p_name, scopes = p_scopes, expires_at = p_expires
        where tenant_id = p_tenant and id = p_id;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, v_key.workspace_id, 'api_key.changed', 'api_key',
        p_id::text, jsonb_build_object('scopes', to_jsonb(p_scopes)), p_trace);
end;
$$;
