-- 0012_lookalike_refusal: a lookalike address has a refusal of its own. Under
-- KZ003 the operator read "already there" and tried other short names.

create or replace function kazsocial_create_organisation(
    p_tenant uuid, p_slug text, p_name_en text, p_name_ar text, p_kind text,
    p_locale text, p_region text, p_user uuid, p_email text, p_folded text,
    p_member uuid, p_roles jsonb, p_owner_key text, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_user uuid;
    v_state text;
    v_role jsonb;
    v_role_id uuid;
    v_owner uuid;
begin
    perform kazsocial_require_database_owner();
    perform kazsocial_access_lock(p_tenant);
    if not kazsocial_insert_tenant(
        p_tenant, p_slug, p_name_en, p_name_ar, p_kind, p_locale, p_region) then
        raise exception 'That short name is taken. هذا الاسم المختصر مستخدم.'
            using errcode = 'KZ003';
    end if;
    insert into users (id, email, email_folded, locale)
        values (p_user, p_email, p_folded, p_locale)
        on conflict (email_folded) do nothing;
    select id, status into v_user, v_state from users where email_folded = p_folded;
    -- The folded address only finds a candidate. It joins letters that two
    -- people's addresses differ by, so the two are compared as they are spelled.
    if lower(normalize((select email from users where id = v_user), NFC))
       <> lower(normalize(p_email, NFC)) then
        raise exception 'Another person has an address that reads like this one. لشخص آخر عنوان يقرأ كهذا.'
            using errcode = 'KZ004';
    end if;
    if v_state <> 'active' then
        raise exception 'That person cannot be used. لا يمكن استخدام هذا الشخص.'
            using errcode = 'KZ002';
    end if;
    insert into members (id, tenant_id, user_id, status, email, joined_at)
        values (p_member, p_tenant, v_user, 'active', p_email, now());
    for v_role in select value from jsonb_array_elements(p_roles) loop
        v_role_id := gen_random_uuid();
        insert into roles (
            id, tenant_id, key, name_en, name_ar, description_en, description_ar,
            builtin, scope)
        values (
            v_role_id, p_tenant, v_role->>'key', v_role->>'name_en', v_role->>'name_ar',
            v_role->>'description_en', v_role->>'description_ar', true, 'tenant');
        insert into role_permissions (id, tenant_id, role_id, permission)
            select gen_random_uuid(), p_tenant, v_role_id, item
            from jsonb_array_elements_text(v_role->'permissions') as item;
        if v_role->>'key' = p_owner_key then
            v_owner := v_role_id;
        end if;
    end loop;
    insert into member_roles (id, tenant_id, member_id, role_id, scope_kind)
        values (gen_random_uuid(), p_tenant, p_member, v_owner, 'tenant');
    perform kazsocial_keep_an_administrator(p_tenant);
    perform kazsocial_audit_append(
        p_tenant, 'system', null, null, 'tenant.created', 'tenant', p_tenant::text,
        jsonb_build_object('slug', p_slug, 'first_member', p_member), p_trace);
end;
$$;
