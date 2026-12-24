-- 0010_who_may_take: taking a grant away asks the same of every call.
--
-- Revoking one grant, removing a member and suspending one all take grants
-- away. Each needs every permission of every grant it takes, for at least as
-- long as the grant runs (0005's rule). A member who leaves by themself takes
-- nothing from anyone.

create function kazsocial_require_may_take(p_tenant uuid, p_actor uuid, p_grants uuid[])
    returns void
    language plpgsql
    as $$
declare
    v_need record;
begin
    for v_need in
        select p.permission, g.expires_at,
               case when g.scope_kind = 'workspace' then g.scope_id end as workspace
        from member_roles g
        join role_permissions p on p.tenant_id = g.tenant_id and p.role_id = g.role_id
        where g.tenant_id = p_tenant and g.id = any(p_grants)
          and (g.expires_at is null or g.expires_at > now())
    loop
        if not kazsocial_member_holds_until(
            p_tenant, p_actor, v_need.permission, v_need.workspace, v_need.expires_at) then
            raise exception 'Nobody takes back a permission they do not hold. لا يسحب أحد صلاحية لا يملكها.'
                using errcode = 'insufficient_privilege', detail = v_need.permission;
        end if;
    end loop;
end;
$$;

create or replace function kazsocial_set_member_status(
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
    elsif p_member <> p_actor then
        perform kazsocial_require_may_take(p_tenant, p_actor, array(
            select id from member_roles where tenant_id = p_tenant and member_id = p_member));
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

create or replace function kazsocial_revoke_grant(
    p_tenant uuid, p_actor uuid, p_grant uuid, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_grant member_roles%rowtype;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'role.assign');
    select * into v_grant from member_roles where tenant_id = p_tenant and id = p_grant;
    if not found then
        raise exception 'No such grant. لا يوجد هذا المنح.' using errcode = 'KZ002';
    end if;
    perform kazsocial_require_may_take(p_tenant, p_actor, array[p_grant]);
    delete from member_roles where tenant_id = p_tenant and id = p_grant;
    perform kazsocial_keep_an_administrator(p_tenant);
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'role.revoked', 'member', v_grant.member_id::text,
        jsonb_build_object('grant', p_grant, 'role', v_grant.role_id), p_trace);
end;
$$;
