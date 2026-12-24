-- 0004_change_setting: one setting of one organisation, changed by a member.
--
-- Only an active member who holds settings.manage for the whole organisation.
-- The old and the new value are audited in the same transaction. A setting is
-- never a secret: it holds at most a reference to one. Whether the id is
-- declared and the value fits it, the caller checks before this; the floors of
-- setting_bounds still refuse here through the table's own trigger.

create function kazsocial_change_tenant_setting(
    p_tenant uuid, p_member uuid, p_key text, p_value jsonb, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_old jsonb;
begin
    if not kazsocial_member_may(p_tenant, p_member, 'settings.manage', null, null, null) then
        raise exception 'This member may not change settings. لا يحق لهذا العضو تعديل الإعدادات.'
            using errcode = 'insufficient_privilege';
    end if;
    -- Two changes of one setting take turns, so each audits what it replaced.
    perform pg_advisory_xact_lock(
        hashtextextended('kazsocial.setting:' || p_tenant::text || ':' || p_key, 0));
    select value into v_old from tenant_settings where tenant_id = p_tenant and key = p_key;
    if v_old is not distinct from p_value then
        return;
    end if;
    insert into tenant_settings (id, tenant_id, key, value, updated_by)
        values (gen_random_uuid(), p_tenant, p_key, p_value, p_member)
        on conflict (tenant_id, key) do update
            set value = excluded.value, updated_by = excluded.updated_by,
                version = tenant_settings.version + 1;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_member, null, 'settings.changed', 'setting', p_key,
        jsonb_build_object('old', v_old, 'new', p_value), p_trace);
end;
$$;
