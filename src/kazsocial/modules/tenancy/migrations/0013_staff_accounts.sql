-- 0013_staff_accounts: custom roles are changed and deleted, members changed,
-- and invitations made, ended and accepted. As in 0005_membership, the check,
-- the change and the audit entry are one transaction.
--
-- Errors as before, and KZ005 a built-in role, KZ006 a role still in use.

-- member_kind: what the invited person becomes. for_workspace: a workspace
-- invitation stays one when its workspace goes (the column would be nulled, and
-- the roles must not then be given for the whole organisation).
alter table invitations
    add column member_kind text not null default 'staff'
        check (member_kind in ('staff', 'contractor', 'agency_partner', 'guest')),
    add column for_workspace boolean not null default false;
update invitations set for_workspace = true where workspace_id is not null;

create function kazsocial_update_role(
    p_tenant uuid, p_actor uuid, p_role uuid, p_name_en text, p_name_ar text,
    p_description_en text, p_description_ar text, p_permissions text[], p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_builtin boolean;
    v_permission text;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'role.manage');
    select builtin into v_builtin from roles where tenant_id = p_tenant and id = p_role;
    if v_builtin is null then
        raise exception 'No such role. لا يوجد هذا الدور.' using errcode = 'KZ002';
    end if;
    if v_builtin then
        raise exception 'A built-in role is fixed. الدور المدمج ثابت.' using errcode = 'KZ005';
    end if;
    if p_permissions is not null then
        -- Holders of the role gain what is added and lose what is taken, for
        -- as long as they hold it: the actor must hold both for ever.
        for v_permission in
            select changed.permission from (
                (select permission from role_permissions
                 where tenant_id = p_tenant and role_id = p_role
                   and permission <> all (p_permissions))
                union
                (select item from unnest(p_permissions) as item
                 where not exists (
                     select 1 from role_permissions
                     where tenant_id = p_tenant and role_id = p_role and permission = item))
            ) as changed
        loop
            if not kazsocial_member_holds_until(p_tenant, p_actor, v_permission, null, null) then
                raise exception 'Nobody changes a permission they do not hold. لا يغيّر أحد صلاحية لا يملكها.'
                    using errcode = 'insufficient_privilege', detail = v_permission;
            end if;
        end loop;
        delete from role_permissions where tenant_id = p_tenant and role_id = p_role;
        insert into role_permissions (id, tenant_id, role_id, permission)
            select gen_random_uuid(), p_tenant, p_role, item from unnest(p_permissions) as item;
    end if;
    update roles
        set name_en = coalesce(p_name_en, name_en),
            name_ar = coalesce(p_name_ar, name_ar),
            description_en = coalesce(p_description_en, description_en),
            description_ar = coalesce(p_description_ar, description_ar)
        where tenant_id = p_tenant and id = p_role;
    perform kazsocial_keep_an_administrator(p_tenant);
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'role.updated', 'role', p_role::text,
        jsonb_build_object('permissions', to_jsonb(p_permissions)), p_trace);
end;
$$;

-- A role goes only when nothing names it. Other modules' rules point at roles
-- and would be emptied by the delete, which could loosen them. Every table with
-- a foreign key on roles is asked, without naming any of them here.
create function kazsocial_delete_role(p_tenant uuid, p_actor uuid, p_role uuid, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_builtin boolean;
    v_key text;
    v_used boolean;
    v_link record;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'role.manage');
    select builtin, key into v_builtin, v_key from roles
        where tenant_id = p_tenant and id = p_role;
    if v_builtin is null then
        raise exception 'No such role. لا يوجد هذا الدور.' using errcode = 'KZ002';
    end if;
    if v_builtin then
        raise exception 'A built-in role is fixed. الدور المدمج ثابت.' using errcode = 'KZ005';
    end if;
    for v_link in
        select c.conrelid::regclass as holder, a.attname as col
        from pg_constraint c
        join pg_attribute a on a.attrelid = c.conrelid and a.attnum = any (c.conkey)
        where c.contype = 'f' and c.confrelid = 'roles'::regclass
          and c.conrelid <> 'role_permissions'::regclass and a.attname <> 'tenant_id'
    loop
        execute format(
            'select exists (select 1 from %s where tenant_id = $1 and %I = $2)',
            v_link.holder, v_link.col)
            into v_used using p_tenant, p_role;
        if v_used then
            raise exception 'That role is in use. هذا الدور مستخدم.' using errcode = 'KZ006';
        end if;
    end loop;
    if exists (
        select 1 from invitations
        where tenant_id = p_tenant and status = 'pending' and expires_at > now()
          and v_key = any (role_keys)) then
        raise exception 'That role is in use. هذا الدور مستخدم.' using errcode = 'KZ006';
    end if;
    delete from roles where tenant_id = p_tenant and id = p_role;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'role.deleted', 'role', p_role::text,
        jsonb_build_object('key', v_key), p_trace);
end;
$$;

-- A member's name, kind and unit. The address and the status are not changed
-- here. A null name or kind, and p_set_unit false, leave it as it is.
create function kazsocial_update_member(
    p_tenant uuid, p_actor uuid, p_member uuid, p_name text, p_kind text,
    p_set_unit boolean, p_unit uuid, p_trace text)
    returns void
    language plpgsql
    as $$
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'member.manage');
    update members
        set display_name = coalesce(p_name, display_name),
            kind = coalesce(p_kind, kind),
            org_unit_id = case when p_set_unit then p_unit else org_unit_id end
        where tenant_id = p_tenant and id = p_member and status <> 'removed';
    if not found then
        raise exception 'No such member. لا يوجد هذا العضو.' using errcode = 'KZ002';
    end if;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'member.updated', 'member', p_member::text,
        jsonb_build_object(
            'name_changed', p_name is not null, 'kind', p_kind,
            'unit_changed', p_set_unit), p_trace);
end;
$$;

-- Refuses unless the member may invite and hand out every one of these roles,
-- here, with no end: a grant made from an invitation has none.
create function kazsocial_require_inviter(
    p_tenant uuid, p_member uuid, p_keys text[], p_workspace uuid)
    returns void
    language plpgsql
    as $$
declare
    v_permission text;
begin
    perform kazsocial_require_permission(p_tenant, p_member, 'member.invite');
    perform kazsocial_require_permission(p_tenant, p_member, 'role.assign');
    if cardinality(p_keys) = 0
       or (select count(*) from roles where tenant_id = p_tenant and key = any (p_keys))
          <> cardinality(p_keys) then
        raise exception 'No such role. لا يوجد هذا الدور.' using errcode = 'KZ002';
    end if;
    for v_permission in
        select p.permission from roles r
        join role_permissions p on p.tenant_id = r.tenant_id and p.role_id = r.id
        where r.tenant_id = p_tenant and r.key = any (p_keys)
    loop
        if not kazsocial_member_holds_until(
            p_tenant, p_member, v_permission, p_workspace, null) then
            raise exception 'Nobody grants a permission they do not hold. لا يمنح أحد صلاحية لا يملكها.'
                using errcode = 'insufficient_privilege', detail = v_permission;
        end if;
    end loop;
end;
$$;

create function kazsocial_create_invitation(
    p_tenant uuid, p_actor uuid, p_id uuid, p_kind text, p_email text, p_folded text,
    p_keys text[], p_workspace uuid, p_hash bytea, p_seconds integer, p_uses integer,
    p_member_kind text, p_trace text)
    returns timestamptz
    language plpgsql
    as $$
declare
    v_expires timestamptz := now() + make_interval(secs => p_seconds);
begin
    perform kazsocial_access_lock(p_tenant);
    if p_workspace is not null and not exists (
        select 1 from workspaces where tenant_id = p_tenant and id = p_workspace) then
        raise exception 'No such workspace. لا توجد مساحة العمل هذه.' using errcode = 'KZ002';
    end if;
    perform kazsocial_require_inviter(p_tenant, p_actor, p_keys, p_workspace);
    insert into invitations (
        id, tenant_id, kind, email, email_folded, role_keys, uses_left, workspace_id,
        for_workspace, invited_by, token_hash, expires_at, member_kind)
    values (
        p_id, p_tenant, p_kind, p_email, p_folded, p_keys, p_uses, p_workspace,
        p_workspace is not null, p_actor, p_hash, v_expires, p_member_kind);
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, p_workspace, 'invitation.created', 'invitation',
        p_id::text,
        jsonb_build_object('kind', p_kind, 'roles', to_jsonb(p_keys), 'uses', p_uses),
        p_trace);
    return v_expires;
end;
$$;

create function kazsocial_end_invitation(
    p_tenant uuid, p_actor uuid, p_id uuid, p_status text, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_old text;
begin
    if p_status not in ('revoked', 'expired') then
        raise exception 'That status cannot be set. لا يمكن تعيين هذه الحالة.'
            using errcode = 'invalid_parameter_value';
    end if;
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'member.invite');
    select status into v_old from invitations
        where tenant_id = p_tenant and id = p_id for update;
    if v_old is null then
        raise exception 'No such invitation. لا توجد هذه الدعوة.' using errcode = 'KZ002';
    end if;
    if v_old = p_status then
        return;
    end if;
    if v_old <> 'pending' then
        raise exception 'That invitation has ended. انتهت هذه الدعوة.' using errcode = 'KZ002';
    end if;
    update invitations set status = p_status where tenant_id = p_tenant and id = p_id;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'invitation.ended', 'invitation', p_id::text,
        jsonb_build_object('status', p_status), p_trace);
end;
$$;

-- One use of a live invitation, and the person is a member with its roles. The
-- caller has checked the token. What the inviter may do is asked again now. A
-- member who is suspended is not woken this way.
create function kazsocial_redeem_invitation(
    p_tenant uuid, p_id uuid, p_member uuid, p_user uuid, p_trace text)
    returns uuid
    language plpgsql
    as $$
declare
    v_invitation invitations%rowtype;
    v_email text;
    v_name text;
    v_member uuid;
    v_status text;
begin
    perform kazsocial_access_lock(p_tenant);
    select * into v_invitation from invitations
        where tenant_id = p_tenant and id = p_id for update;
    if not found or v_invitation.status <> 'pending' or v_invitation.expires_at <= now()
       or v_invitation.uses_left < 1 or v_invitation.invited_by is null
       or (v_invitation.for_workspace and v_invitation.workspace_id is null) then
        raise exception 'That invitation cannot be used. لا يمكن استخدام هذه الدعوة.'
            using errcode = 'KZ002';
    end if;
    select u.email, u.display_name into v_email, v_name
        from kazsocial_find_user(p_user, null) as u
        where u.status = 'active' and u.email_verified;
    if v_email is null
       or (v_invitation.kind = 'email'
           and lower(normalize(v_email, nfc)) <> lower(normalize(v_invitation.email, nfc))) then
        raise exception 'That person cannot use it. لا يمكن لهذا الشخص استخدامها.'
            using errcode = 'KZ002';
    end if;
    perform kazsocial_require_inviter(
        p_tenant, v_invitation.invited_by, v_invitation.role_keys, v_invitation.workspace_id);
    select id, status into v_member, v_status from members
        where tenant_id = p_tenant and user_id = p_user;
    if v_member is null then
        v_member := p_member;
        insert into members (
            id, tenant_id, user_id, status, kind, display_name, email, joined_at)
        values (
            v_member, p_tenant, p_user, 'active', v_invitation.member_kind, v_name, v_email,
            now());
    elsif v_status = 'removed' then
        update members
            set status = 'active', kind = v_invitation.member_kind, email = v_email,
                joined_at = now(), removed_at = null
            where tenant_id = p_tenant and id = v_member;
    else
        raise exception 'That person is already a member. هذا الشخص عضو بالفعل.'
            using errcode = 'KZ003';
    end if;
    insert into member_roles (
        id, tenant_id, member_id, role_id, scope_kind, scope_id, granted_by)
    select gen_random_uuid(), p_tenant, v_member, r.id,
           case when v_invitation.for_workspace then 'workspace' else 'tenant' end,
           v_invitation.workspace_id, v_invitation.invited_by
    from roles r
    where r.tenant_id = p_tenant and r.key = any (v_invitation.role_keys)
    on conflict do nothing;
    update invitations
        set uses_left = uses_left - 1,
            status = case when uses_left = 1 then 'accepted' else status end,
            accepted_at = now(),
            accepted_member_id = v_member
        where tenant_id = p_tenant and id = p_id;
    perform kazsocial_audit_append(
        p_tenant, 'member', v_member, v_invitation.workspace_id, 'invitation.accepted',
        'member', v_member::text,
        jsonb_build_object(
            'invitation', p_id, 'invited_by', v_invitation.invited_by,
            'roles', to_jsonb(v_invitation.role_keys)),
        p_trace);
    return v_member;
end;
$$;
