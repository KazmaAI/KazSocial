-- 0018_member_name: a member's name, for a module that may not read the table.
create function kazsocial_member_name(p_tenant uuid, p_member uuid) returns text
    language sql
    stable
    as $$
    select coalesce(display_name, '') from members where tenant_id = p_tenant and id = p_member
$$;
