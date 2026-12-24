-- 0003_member_exists: whether a member's row is still there, for a module that
-- keeps a member's name on a record and must not read the members table.

create function kazsocial_member_exists(p_tenant uuid, p_member uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (select 1 from members where tenant_id = p_tenant and id = p_member);
$$;
