-- The active members of an organisation who hold a permission: those an alert is told to.
create function kazsocial_members_who_may(p_tenant uuid, p_permission text) returns setof uuid
    language sql stable
    as $$
    select id from members
    where tenant_id = p_tenant and status = 'active'
      and kazsocial_member_may(p_tenant, id, p_permission)
$$;
