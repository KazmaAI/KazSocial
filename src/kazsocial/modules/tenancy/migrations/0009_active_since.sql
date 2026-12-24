-- 0009_active_since: whether a member is active and was one already at a time.
--
-- A removed member who is added again comes back under the same id, and
-- joined_at is set again then (0007). What they did before that belongs to the
-- membership that ended, and this answers no for it.

create function kazsocial_member_active_since(p_tenant uuid, p_member uuid, p_at timestamptz)
    returns boolean
    language sql
    stable
    as $$
    select kazsocial_member_active(p_tenant, p_member) and not exists (
        select 1 from members m
        where m.tenant_id = p_tenant and m.id = p_member and m.joined_at > p_at);
$$;
