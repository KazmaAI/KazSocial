-- 0039_new_organisation_held: a new organisation starts held.
--
-- Nothing of it is sent until someone presses Start on the first-use page, which
-- releases this stop. It hangs on the audit line that only creating an
-- organisation writes, so it is made in the same transaction or not at all.

create function kazsocial_hold_new_organisation()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_bind_organisation(NEW.tenant_id);
    insert into kill_switches (id, tenant_id, scope, scope_id, engaged, reason, engaged_at, via)
        values (gen_random_uuid(), NEW.tenant_id, 'tenant', NEW.tenant_id, true,
                'New: not started yet. جديدة: لم تبدأ بعد.', now(), 'new_organisation')
        on conflict (tenant_id, scope, scope_id) do nothing;
    return null;
end;
$$;

create trigger audit_log_hold_new_organisation
    after insert on audit_log
    for each row when (NEW.action = 'tenant.created')
    execute function kazsocial_hold_new_organisation();
