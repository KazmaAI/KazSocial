-- Change a workspace's names, language or time zone, from the version that was read.
create function kazsocial_update_workspace(
    p_tenant uuid, p_actor uuid, p_workspace uuid, p_version timestamptz, p_name_en text,
    p_name_ar text, p_locale text, p_timezone text, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_updated timestamptz;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'workspace.manage');
    select updated_at into v_updated from workspaces
        where tenant_id = p_tenant and id = p_workspace and status = 'active' for update;
    if v_updated is null then
        raise exception 'No such open workspace. لا توجد مساحة عمل مفتوحة بهذا.' using errcode = 'KZ002';
    end if;
    if p_version is not null and v_updated <> p_version then
        raise exception 'It changed since you read it. تغيّر بعد أن قرأته.'
            using errcode = 'KZ011';
    end if;
    update workspaces
        set name_en = coalesce(p_name_en, name_en), name_ar = coalesce(p_name_ar, name_ar),
            default_locale = coalesce(p_locale, default_locale),
            timezone = coalesce(p_timezone, timezone)
        where tenant_id = p_tenant and id = p_workspace;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, p_workspace, 'workspace.updated', 'workspace',
        p_workspace::text, '{}'::jsonb, p_trace);
end;
$$;
