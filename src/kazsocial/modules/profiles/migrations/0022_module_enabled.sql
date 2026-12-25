-- 0022_module_enabled: whether a module is on, for a module that may not read
-- the table.
create function kazsocial_profile_module_enabled(p_tenant uuid, p_module text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from profile_modules
        where tenant_id = p_tenant and module_id = p_module and enabled)
$$;
