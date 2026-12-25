-- 0015_rows_for_others: what higher modules ask of people, members and roles.
-- Each runs as its caller, so row security applies as it did.

create function kazsocial_user_row(p_user uuid)
    returns users
    language sql
    stable
    as $$
    select * from users where id = p_user;
$$;

-- The person's row, locked until the transaction ends.
create function kazsocial_locked_user(p_user uuid)
    returns users
    language sql
    as $$
    select * from users where id = p_user for update;
$$;

create function kazsocial_member_row(p_tenant uuid, p_member uuid)
    returns members
    language sql
    stable
    as $$
    select * from members where tenant_id = p_tenant and id = p_member;
$$;

create function kazsocial_user_is_member(p_tenant uuid, p_user uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (select 1 from members
                   where tenant_id = p_tenant and user_id = p_user and status = 'active');
$$;

create function kazsocial_role_holder_users(p_tenant uuid, p_role uuid)
    returns setof uuid
    language sql
    stable
    as $$
    select m.user_id from member_roles g
        join members m on m.tenant_id = g.tenant_id and m.id = g.member_id
        where g.tenant_id = p_tenant and g.role_id = p_role;
$$;

create function kazsocial_role_keys(p_ids uuid[])
    returns text[]
    language sql
    stable
    as $$
    select array(select key from roles where id = any(p_ids) order by key);
$$;

create function kazsocial_role_id(p_key text)
    returns uuid
    language sql
    stable
    as $$
    select id from roles where key = p_key;
$$;

-- The organisation's members by id, for a question asked of each.
create function kazsocial_member_ids(p_tenant uuid)
    returns table (tenant_id uuid, id uuid)
    language sql
    stable
    as $$
    select m.tenant_id, m.id from members m where m.tenant_id = p_tenant;
$$;
