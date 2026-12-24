-- 0002_tenant_ids: the organisations, through storage's own contract.
--
-- Another module that must walk every organisation (installing global rules,
-- reconciling stored choices) calls this instead of reading the tenants table.

create function kazsocial_tenant_ids()
    returns setof uuid
    language sql
    stable
    as $$
    select id from tenants order by id;
$$;
