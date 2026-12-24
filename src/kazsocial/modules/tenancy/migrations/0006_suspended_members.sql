-- 0006_suspended_members: a member of a suspended organisation may do nothing.
--
-- Every member's right and every approval press is judged by one of these two.
-- Both now also ask storage whether the organisation is active. Nothing is
-- changed in the rows, so on resuming each member holds what they held.

create or replace function kazsocial_member_may(
    p_tenant uuid, p_member uuid, p_permission text,
    p_workspace uuid default null, p_account uuid default null, p_org_unit uuid default null)
    returns boolean
    language sql
    stable
    as $$
    select kazsocial_tenant_active(p_tenant) and exists (
        select 1
        from member_roles g
        join role_permissions p
          on p.tenant_id = g.tenant_id and p.role_id = g.role_id
        join members m
          on m.tenant_id = g.tenant_id and m.id = g.member_id
        where g.tenant_id = p_tenant
          and g.member_id = p_member
          and g.principal_kind = 'member'
          and m.status = 'active'
          and p.permission = p_permission
          and (g.expires_at is null or g.expires_at > now())
          and g.conditions = '[]'::jsonb
          and (
              g.scope_kind = 'tenant'
              or (g.scope_kind = 'workspace' and p_workspace is not null
                  and g.scope_id = p_workspace)
              or (g.scope_kind = 'account' and p_account is not null
                  and g.scope_id = p_account)
              or (g.scope_kind = 'org_unit' and p_org_unit is not null
                  and g.scope_id = p_org_unit)
          )
    );
$$;

create or replace function kazsocial_member_active(p_tenant uuid, p_member uuid)
    returns boolean
    language sql
    stable
    as $$
    select kazsocial_tenant_active(p_tenant) and coalesce(
        (select status = 'active' from members
         where tenant_id = p_tenant and id = p_member),
        false);
$$;
