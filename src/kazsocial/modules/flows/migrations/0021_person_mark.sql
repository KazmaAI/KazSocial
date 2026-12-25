-- 0021_person_mark: the final question before a send knows the agent's mark.
-- A version that asks for a person leaves only on a person's approval of
-- exactly that version. The rest of the function is 0019's.

create or replace function kazsocial_send_stopped(
    p_tenant uuid, p_interaction uuid, p_draft uuid, p_version integer, p_people uuid[],
    p_account uuid, p_action text, p_decision uuid,
    p_flow uuid, p_flow_approval text, p_flow_policy uuid,
    p_private boolean, p_thread uuid, p_template uuid, p_text text, p_no_window boolean,
    p_use text, p_modules text[], p_options text[], p_settings text)
    returns text
    language plpgsql
    stable
    as $$
begin
    return (
        select case
            when r.revoked not in ('', 'stop_pending') then r.revoked
            when kazsocial_platform_noted(p_tenant, p_account, p_interaction) then 'noted'
            when s.account <> '' then s.account
            when exists (
                select 1 from kazsocial_stop_covering(
                    p_tenant, kazsocial_account_workspace(p_tenant, p_account),
                    p_account, p_action, true)
            ) then 'stopped'
            when s.approval <> '' then s.approval
            when kazsocial_version_needs_person(p_tenant, p_draft, p_version)
                 and not kazsocial_person_approved(p_tenant, p_decision, p_draft, p_version)
                 then 'needs_person'
            when p_flow is not null and not exists (
                select 1 from flows f
                where f.tenant_id = p_tenant and f.id = p_flow and f.status = 'active'
                  and f.approval = p_flow_approval
                  and f.approval_policy_id is not distinct from p_flow_policy
            ) then 'flow_changed'
            when p_private and not kazsocial_private_open(
                p_tenant, p_account, p_thread, p_template, p_text, p_no_window
            ) then 'window'
            when kazsocial_send_settings(
                p_tenant, p_account, p_use, p_modules, p_options
            ) is distinct from p_settings then 'settings_changed'
            else r.revoked
        end
        from (select kazsocial_dispatch_revoked(
                  p_tenant, p_interaction, p_draft, p_people) as revoked) as r,
             (select kazsocial_account_stops(
                         p_tenant, p_account, p_draft, p_version) as account,
                     kazsocial_approval_stops(p_tenant, p_decision) as approval) as s);
end;
$$;
