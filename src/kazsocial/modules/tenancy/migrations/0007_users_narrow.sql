-- 0007_users_narrow: the runtime's role reads no list of addresses.
--
-- users belongs to no organisation, so it has no row security. The runtime's
-- role is given no right on it (prepare_runtime_role) and reaches it through
-- these three: one person by id or by the whole folded address, a new person,
-- and a yes or no. None of them lists. They run as the owner, with pg_temp
-- named last so a temporary "users" does not answer for the real one.

alter function kazsocial_create_user(uuid, text, text, text, text)
    security definer set search_path = public, pg_temp;
alter function kazsocial_find_user(uuid, text)
    security definer set search_path = public, pg_temp;

create function kazsocial_user_usable(p_user uuid)
    returns boolean
    language sql
    stable
    security definer
    set search_path = public, pg_temp
    as $$
    select exists (select 1 from users where id = p_user and status = 'active');
$$;

create or replace function kazsocial_add_member(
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
    if not kazsocial_user_usable(p_user) then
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
