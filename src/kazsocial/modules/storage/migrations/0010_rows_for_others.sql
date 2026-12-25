-- 0010_rows_for_others: what higher modules ask of the organisation's row and
-- files. Each runs as its caller, so row security applies as it did.

create function kazsocial_active_tenant_ids()
    returns setof uuid
    language sql
    stable
    as $$
    select id from tenants where status = 'active' order by id;
$$;

-- The whole row, locked until the transaction ends. A row of nulls when none.
create function kazsocial_locked_tenant(p_tenant uuid)
    returns tenants
    language sql
    as $$
    select * from tenants where id = p_tenant for update;
$$;

create function kazsocial_tenant_timezone(p_tenant uuid)
    returns text
    language sql
    stable
    as $$
    select timezone from tenants where id = p_tenant;
$$;

create function kazsocial_tenant_has_files(p_tenant uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (select 1 from media_objects where tenant_id = p_tenant);
$$;
