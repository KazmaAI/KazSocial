-- 0005_membership: organisations, workspaces, people, members, roles and grants,
-- each change in one function so that the check, the change and the audit entry
-- are one transaction.
--
-- Who may call what. Creating an organisation and changing its status belong to
-- the database's owner: every other role is refused here and by the row security
-- of tenants. Every later change names the acting member, who must hold the
-- permission for the whole organisation, and nobody hands out, wakes or takes
-- back a permission they do not hold for at least as long.
--
-- Changes of one organisation's members, roles and grants take turns on one
-- lock, and each check after the lock reads what the change before it committed.
--
-- Errors: insufficient_privilege (the detail names the permission),
-- KZ001 the last administrator, KZ002 not found, KZ003 already there.

create function kazsocial_access_lock(p_tenant uuid)
    returns void
    language plpgsql
    as $$
begin
    if current_setting('transaction_isolation') <> 'read committed' then
        raise exception 'Access changes run at read committed. تغييرات الصلاحيات تعمل بعزل read committed.'
            using errcode = 'invalid_transaction_state';
    end if;
    perform pg_advisory_xact_lock(hashtextextended('kazsocial.access:' || p_tenant::text, 0));
end;
$$;

create function kazsocial_require_permission(p_tenant uuid, p_member uuid, p_permission text)
    returns void
    language plpgsql
    as $$
begin
    if not kazsocial_member_may(p_tenant, p_member, p_permission) then
        raise exception 'This member may not do that. لا يحق لهذا العضو ذلك.'
            using errcode = 'insufficient_privilege', detail = p_permission;
    end if;
end;
$$;

-- Whether the member holds the permission until p_until (null is for ever), for
-- the whole organisation or for the workspace named.
create function kazsocial_member_holds_until(
    p_tenant uuid, p_member uuid, p_permission text, p_workspace uuid, p_until timestamptz)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from member_roles g
        join role_permissions p on p.tenant_id = g.tenant_id and p.role_id = g.role_id
        join members m on m.tenant_id = g.tenant_id and m.id = g.member_id
        where g.tenant_id = p_tenant
          and g.member_id = p_member
          and g.principal_kind = 'member'
          and m.status = 'active'
          and p.permission = p_permission
          and g.conditions = '[]'::jsonb
          and (g.expires_at is null
               or (g.expires_at > now() and p_until is not null and g.expires_at >= p_until))
          and (g.scope_kind = 'tenant'
               or (g.scope_kind = 'workspace' and p_workspace is not null
                   and g.scope_id = p_workspace))
    );
$$;

-- Refuses unless one active member still administers, without an end date: may
-- invite members, change them and grant roles. Called after the change, so the
-- change is rolled back.
create function kazsocial_keep_an_administrator(p_tenant uuid)
    returns void
    language plpgsql
    as $$
begin
    if not exists (
        select 1 from members m
        where m.tenant_id = p_tenant and m.status = 'active'
          and not exists (
              select 1
              from unnest(array['member.invite', 'member.manage', 'role.assign']) as need(permission)
              where not exists (
                  select 1
                  from member_roles g
                  join role_permissions p
                    on p.tenant_id = g.tenant_id and p.role_id = g.role_id
                  where g.tenant_id = p_tenant and g.member_id = m.id
                    and g.principal_kind = 'member' and g.scope_kind = 'tenant'
                    and g.conditions = '[]'::jsonb and g.expires_at is null
                    and p.permission = need.permission))
    ) then
        raise exception 'The last administrator stays. لا يمكن إزالة آخر مسؤول.'
            using errcode = 'KZ001';
    end if;
end;
$$;

create function kazsocial_create_organisation(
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

create function kazsocial_set_tenant_status(
    p_tenant uuid, p_status text, p_reason text, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_old text;
begin
    v_old := kazsocial_change_tenant_status(p_tenant, p_status);
    if v_old is null then
        raise exception 'That organisation cannot change its status. لا يمكن تغيير حالة هذه الجهة.'
            using errcode = 'KZ002';
    end if;
    if v_old = p_status then
        return;
    end if;
    perform kazsocial_audit_append(
        p_tenant, 'system', null, null, 'tenant.status_changed', 'tenant', p_tenant::text,
        jsonb_build_object('old', v_old, 'new', p_status, 'reason', p_reason), p_trace);
end;
$$;

create function kazsocial_create_workspace(
    p_tenant uuid, p_actor uuid, p_id uuid, p_org_unit uuid, p_slug text,
    p_name_en text, p_name_ar text, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_slug text := p_slug;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'workspace.create');
    if exists (select 1 from workspaces where tenant_id = p_tenant and slug = v_slug) then
        v_slug := v_slug || '-' || right(p_id::text, 12);
    end if;
    insert into workspaces (id, tenant_id, org_unit_id, slug, name_en, name_ar)
        values (p_id, p_tenant, p_org_unit, v_slug, p_name_en, p_name_ar);
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, p_id, 'workspace.created', 'workspace', p_id::text,
        jsonb_build_object('slug', v_slug), p_trace);
end;
$$;

-- A person, who belongs to no organisation yet. False when the address is taken.
create function kazsocial_create_user(
    p_id uuid, p_email text, p_folded text, p_name text, p_locale text)
    returns boolean
    language plpgsql
    as $$
begin
    insert into users (id, email, email_folded, display_name, locale)
        values (p_id, p_email, p_folded, p_name, p_locale)
        on conflict (email_folded) do nothing;
    return found;
end;
$$;

-- One person by id or by folded address, as identity reads them.
create function kazsocial_find_user(p_id uuid, p_folded text)
    returns table (
        id uuid, email text, display_name text, locale text, status text,
        email_verified boolean, created_at timestamptz)
    language sql
    stable
    as $$
    select u.id, u.email, u.display_name, u.locale, u.status,
           u.email_verified_at is not null, u.created_at
    from users u
    where (p_id is not null and u.id = p_id)
       or (p_folded is not null and u.email_folded = p_folded);
$$;

create function kazsocial_add_member(
    p_tenant uuid, p_actor uuid, p_id uuid, p_user uuid, p_email text,
    p_name text, p_kind text, p_org_unit uuid, p_trace text)
    returns uuid
    language plpgsql
    as $$
declare
    v_id uuid;
    v_status text;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'member.invite');
    if not exists (select 1 from users where id = p_user and status = 'active') then
        raise exception 'That person cannot be used. لا يمكن استخدام هذا الشخص.'
            using errcode = 'KZ002';
    end if;
    select id, status into v_id, v_status from members
        where tenant_id = p_tenant and user_id = p_user;
    if v_id is null then
        v_id := p_id;
        insert into members (
            id, tenant_id, user_id, status, kind, display_name, email, org_unit_id, joined_at)
        values (
            v_id, p_tenant, p_user, 'active', p_kind, p_name, p_email, p_org_unit, now());
    elsif v_status = 'removed' then
        -- Removal took every grant, so the member comes back holding nothing.
        update members
            set status = 'active', kind = p_kind, display_name = p_name, email = p_email,
                org_unit_id = p_org_unit, joined_at = now(), removed_at = null
            where tenant_id = p_tenant and id = v_id;
    else
        raise exception 'That person is already a member. هذا الشخص عضو بالفعل.'
            using errcode = 'KZ003';
    end if;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'member.added', 'member', v_id::text,
        jsonb_build_object('kind', p_kind), p_trace);
    return v_id;
end;
$$;

create function kazsocial_set_member_status(
    p_tenant uuid, p_actor uuid, p_member uuid, p_status text, p_reason text, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_old text;
    v_need record;
    v_removed integer := 0;
begin
    if p_status not in ('active', 'suspended', 'removed') then
        raise exception 'That status cannot be set. لا يمكن تعيين هذه الحالة.'
            using errcode = 'invalid_parameter_value';
    end if;
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(
        p_tenant, p_actor,
        case when p_status = 'removed' then 'member.remove' else 'member.manage' end);
    select status into v_old from members
        where tenant_id = p_tenant and id = p_member for update;
    if v_old is null then
        raise exception 'No such member. لا يوجد هذا العضو.' using errcode = 'KZ002';
    end if;
    if v_old = p_status then
        return;
    end if;
    if v_old = 'removed' then
        raise exception 'A removed member is added again, not switched back. العضو المُزال يُضاف من جديد.'
            using errcode = 'KZ003';
    end if;
    if p_status = 'active' then
        -- Waking a member hands out what their grants hold.
        for v_need in
            select p.permission, g.expires_at,
                   case when g.scope_kind = 'workspace' then g.scope_id end as workspace
            from member_roles g
            join role_permissions p on p.tenant_id = g.tenant_id and p.role_id = g.role_id
            where g.tenant_id = p_tenant and g.member_id = p_member
              and (g.expires_at is null or g.expires_at > now())
        loop
            if not kazsocial_member_holds_until(
                p_tenant, p_actor, v_need.permission, v_need.workspace, v_need.expires_at) then
                raise exception 'This member may not give that back. لا يحق لهذا العضو إعادة ذلك.'
                    using errcode = 'insufficient_privilege', detail = v_need.permission;
            end if;
        end loop;
    end if;
    if p_status = 'removed' then
        delete from member_roles where tenant_id = p_tenant and member_id = p_member;
        get diagnostics v_removed = row_count;
    end if;
    update members
        set status = p_status,
            removed_at = case when p_status = 'removed' then now() end
        where tenant_id = p_tenant and id = p_member;
    perform kazsocial_keep_an_administrator(p_tenant);
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'member.status_changed', 'member', p_member::text,
        jsonb_build_object(
            'old', v_old, 'new', p_status, 'reason', p_reason, 'grants_removed', v_removed),
        p_trace);
end;
$$;

create function kazsocial_create_role(
    p_tenant uuid, p_actor uuid, p_id uuid, p_key text, p_name_en text, p_name_ar text,
    p_description_en text, p_description_ar text, p_permissions text[], p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_permission text;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'role.manage');
    foreach v_permission in array p_permissions loop
        perform kazsocial_require_permission(p_tenant, p_actor, v_permission);
    end loop;
    insert into roles (
        id, tenant_id, key, name_en, name_ar, description_en, description_ar, scope)
    values (
        p_id, p_tenant, p_key, p_name_en, p_name_ar, p_description_en, p_description_ar,
        'tenant')
    on conflict (tenant_id, key) do nothing;
    if not found then
        raise exception 'That role key is taken. مفتاح الدور مستخدم.' using errcode = 'KZ003';
    end if;
    insert into role_permissions (id, tenant_id, role_id, permission)
        select gen_random_uuid(), p_tenant, p_id, item from unnest(p_permissions) as item;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'role.created', 'role', p_id::text,
        jsonb_build_object('key', p_key, 'permissions', to_jsonb(p_permissions)), p_trace);
end;
$$;

create function kazsocial_grant_role(
    p_tenant uuid, p_actor uuid, p_id uuid, p_member uuid, p_role uuid,
    p_scope_kind text, p_scope_id uuid, p_expires timestamptz, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_permission text;
    v_status text;
begin
    if p_scope_kind not in ('tenant', 'workspace') or p_expires <= now() then
        raise exception 'That grant cannot be made. لا يمكن منح ذلك.'
            using errcode = 'invalid_parameter_value';
    end if;
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'role.assign');
    select status into v_status from members where tenant_id = p_tenant and id = p_member;
    if v_status is distinct from 'active'
       or not exists (select 1 from roles where tenant_id = p_tenant and id = p_role)
       or (p_scope_kind = 'workspace' and not exists (
            select 1 from workspaces where tenant_id = p_tenant and id = p_scope_id)) then
        raise exception 'No such active member, role or workspace. لا يوجد عضو نشط أو دور أو مساحة عمل بهذا.'
            using errcode = 'KZ002';
    end if;
    for v_permission in
        select permission from role_permissions where tenant_id = p_tenant and role_id = p_role
    loop
        if not kazsocial_member_holds_until(
            p_tenant, p_actor, v_permission, p_scope_id, p_expires) then
            raise exception 'Nobody grants a permission they do not hold. لا يمنح أحد صلاحية لا يملكها.'
                using errcode = 'insufficient_privilege', detail = v_permission;
        end if;
    end loop;
    insert into member_roles (
        id, tenant_id, member_id, role_id, scope_kind, scope_id, expires_at, granted_by)
    values (p_id, p_tenant, p_member, p_role, p_scope_kind, p_scope_id, p_expires, p_actor)
    on conflict do nothing;
    if not found then
        raise exception 'That grant is already there. هذا المنح موجود.' using errcode = 'KZ003';
    end if;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'role.granted', 'member', p_member::text,
        jsonb_build_object(
            'grant', p_id, 'role', p_role, 'scope', p_scope_kind, 'scope_id', p_scope_id,
            'expires_at', p_expires),
        p_trace);
end;
$$;

create function kazsocial_revoke_grant(p_tenant uuid, p_actor uuid, p_grant uuid, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_grant member_roles%rowtype;
    v_permission text;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'role.assign');
    select * into v_grant from member_roles where tenant_id = p_tenant and id = p_grant;
    if not found then
        raise exception 'No such grant. لا يوجد هذا المنح.' using errcode = 'KZ002';
    end if;
    for v_permission in
        select permission from role_permissions
        where tenant_id = p_tenant and role_id = v_grant.role_id
    loop
        if not kazsocial_member_may(
            p_tenant, p_actor, v_permission,
            case when v_grant.scope_kind = 'workspace' then v_grant.scope_id end) then
            raise exception 'Nobody takes back a permission they do not hold. لا يسحب أحد صلاحية لا يملكها.'
                using errcode = 'insufficient_privilege', detail = v_permission;
        end if;
    end loop;
    delete from member_roles where tenant_id = p_tenant and id = p_grant;
    perform kazsocial_keep_an_administrator(p_tenant);
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'role.revoked', 'member', v_grant.member_id::text,
        jsonb_build_object('grant', p_grant, 'role', v_grant.role_id), p_trace);
end;
$$;
