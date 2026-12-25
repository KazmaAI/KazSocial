-- 0041_new_organisation_held: a new organisation starts held.
--
-- Nothing of it is sent until someone presses Start on the first-use page, which
-- releases this stop. It hangs on the audit line that only creating an
-- organisation writes, so it is made in the same transaction or not at all.
--
-- The staff's own chat stays open under this first hold, or the bot that setup
-- needs could not be connected. A stop a member engages covers it again: that
-- moves engaged_at, and a release sets released_at.

create function kazsocial_hold_new_organisation()
    returns trigger
    language plpgsql
    as $$
begin
    -- The audit line itself passed row security, so the organisation is bound.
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

create or replace function kazsocial_stop_covering(
    p_tenant uuid, p_workspace uuid, p_account uuid, p_action text, p_autonomous boolean)
    returns setof kill_switches
    language sql
    stable
    as $$
    select * from kill_switches
    where engaged and tenant_id = p_tenant
        and not (coalesce(via, '') = 'new_organisation' and released_at is null
                 and engaged_at = created_at and p_action like 'channel.%')
        and (
        scope = 'tenant'
        or (scope = 'workspace' and scope_id = p_workspace)
        or (scope = 'account' and scope_id = p_account)
        or (scope = 'action_type' and action in ('', p_action))
        or (scope = 'autonomous' and p_autonomous))
$$;
