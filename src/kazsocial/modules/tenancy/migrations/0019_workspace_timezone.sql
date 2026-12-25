-- The zone a workspace's times are chosen and read in. For the screens of
-- what waits to be sent.
create function kazsocial_workspace_timezone(p_tenant uuid, p_workspace uuid)
    returns text
    language sql
    stable
    as $$
    select timezone from workspaces where tenant_id = p_tenant and id = p_workspace;
$$;
