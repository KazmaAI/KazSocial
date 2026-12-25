-- 0032_what_stops_a_send: the stop switches and the approval, each as one
-- function, so that the last question before a send and the governor's own
-- check ask the same rule.

-- The engaged switches that cover one action. The adapter leaves out the
-- actions that only remove words, which no switch covers.
create function kazsocial_stop_covering(
    p_tenant uuid, p_workspace uuid, p_account uuid, p_action text, p_autonomous boolean)
    returns setof kill_switches
    language sql
    stable
    as $$
    select * from kill_switches
    where engaged and tenant_id = p_tenant and (
        scope = 'tenant'
        or (scope = 'workspace' and scope_id = p_workspace)
        or (scope = 'account' and scope_id = p_account)
        or (scope = 'action_type' and action in ('', p_action))
        or (scope = 'autonomous' and p_autonomous))
$$;

-- Why the approval a decision rests on permits its send no more. '' where it
-- does, or where the decision needed none. A decision that is not there stops.
create function kazsocial_approval_stops(p_tenant uuid, p_decision uuid)
    returns text
    language sql
    stable
    as $$
    select case
        when d.id is null then 'approval'
        when d.approval_request_id is null then ''
        when kazsocial_approval_expired(d.approval_request_id) then 'approval_expired'
        when kazsocial_approval_lapsed(d.approval_request_id) then 'approver_left'
        when not kazsocial_request_permits(p_tenant, d.approval_request_id) then 'approval'
        else ''
    end
    from (select 1) as here
    left join governor_decisions d on d.tenant_id = p_tenant and d.id = p_decision;
$$;

-- The settings a person or an operator turns to stop sending, as they stand:
-- crisis mode, the circuit of this use (not its daily limit, which is a quota)
-- and the switches named. It judges nothing. A send reads it before the
-- governor is asked and again as it leaves: what differs is asked anew, so the
-- governor stays the only place that says what a setting means.
create function kazsocial_send_settings(
    p_tenant uuid, p_account uuid, p_use text, p_modules text[], p_options text[])
    returns text
    language sql
    stable
    as $$
    select jsonb_build_object(
        'crisis', coalesce((
            select level from crisis_modes
            where tenant_id = p_tenant
              and workspace_id = kazsocial_account_workspace(p_tenant, p_account)), 'none'),
        'circuit', (
            select jsonb_build_array(
                c.id, c.mode, c.allowed_person_ids, c.allowed_lists, c.allowed_tags,
                c.members_allowed)
            from governor_circuits c
            where c.tenant_id = p_tenant and c.account_id = p_account and c.use = p_use
              and not c.archived),
        'default', kazsocial_tenant_setting_text(p_tenant, 'governor.circuit.default'),
        'modules', (
            select jsonb_agg(kazsocial_profile_module_enabled(p_tenant, m.id) order by m.n)
            from unnest(p_modules) with ordinality as m(id, n)),
        'options', (
            select jsonb_agg(kazsocial_option_enabled(p_tenant, o.id) order by o.n)
            from unnest(p_options) with ordinality as o(id, n))
    )::text
$$;
