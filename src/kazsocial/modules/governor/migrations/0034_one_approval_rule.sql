-- 0034_one_approval_rule: one rule for every place a person decides or edits.
--
-- A chat card and the web ask the same two functions, and the audit line of a
-- decision and of a member's edit is written here, so neither can leave it out.

-- Why this member may not decide this request now, or null.
create function kazsocial_approval_refusal(p_tenant uuid, p_member uuid, p_request uuid)
    returns text
    language sql
    stable
    as $$
    select coalesce(
        kazsocial_approval_block(p_tenant, p_member, p_request),
        case when exists (
            select 1 from approval_decisions
            where tenant_id = p_tenant and request_id = p_request and decided_by = p_member
        ) then 'already decided' end)
$$;

-- May this member change the words a pending request is about: they may
-- decide it, and they hold both edit rights on the draft's account.
create function kazsocial_may_edit_request(
    p_tenant uuid, p_member uuid, p_request uuid, p_draft uuid)
    returns boolean
    language sql
    stable
    as $$
    select coalesce(
        kazsocial_approval_block(p_tenant, p_member, p_request) is null
        and kazsocial_member_may(p_tenant, p_member, 'draft.edit', a.ws, a.account,
                                 kazsocial_workspace_org_unit(p_tenant, a.ws))
        and kazsocial_member_may(p_tenant, p_member, 'approval.edit_and_approve', a.ws, a.account,
                                 kazsocial_workspace_org_unit(p_tenant, a.ws)),
        false)
    from (
        select d.account, kazsocial_account_workspace(p_tenant, d.account) as ws
        from (select kazsocial_draft_account(p_tenant, p_draft) as account) as d
    ) as a
$$;

-- What a chat card of this member should now say, or null while it may still
-- be pressed: the request's status, or ``pending`` when they decided on the web.
create function kazsocial_request_closing(p_tenant uuid, p_request uuid, p_member uuid)
    returns text
    language sql
    stable
    as $$
    select case
        when r.status <> 'pending' then r.status
        when exists (
            select 1 from approval_decisions d
            where d.tenant_id = p_tenant and d.request_id = p_request
              and d.decided_by = p_member and d.channel = 'web'
        ) then r.status
    end
    from approval_requests r
    where r.tenant_id = p_tenant and r.id = p_request
$$;

create function kazsocial_audit_approval_decision()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_audit_append(
        NEW.tenant_id, 'member', NEW.decided_by,
        (select workspace_id from approval_requests
         where tenant_id = NEW.tenant_id and id = NEW.request_id),
        'approval.' || NEW.decision, 'approval_request', NEW.request_id::text,
        jsonb_build_object('channel', NEW.channel, 'draft_version', NEW.draft_version), null);
    return NEW;
end;
$$;

-- After the tally (triggers run by name), so every path locks in one order.
create trigger approval_decisions_zz_audit
    after insert on approval_decisions
    for each row execute function kazsocial_audit_approval_decision();

-- A member's new words for a draft somebody is asked to approve. The version is
-- written before the draft moves to it, so the request is still pending here.
create function kazsocial_audit_member_edit()
    returns trigger
    language plpgsql
    as $$
declare
    request record;
begin
    if NEW.written_by is null or NEW.by_agent then
        return NEW;
    end if;
    for request in
        select id, workspace_id from approval_requests
        where tenant_id = NEW.tenant_id and draft_id = NEW.draft_id and status = 'pending'
        order by id
    loop
        perform kazsocial_audit_append(
            NEW.tenant_id, 'member', NEW.written_by, request.workspace_id,
            'approval.edit', 'approval_request', request.id::text,
            jsonb_build_object('draft_version', NEW.number), null);
    end loop;
    return NEW;
end;
$$;

create trigger conv_draft_versions_audit_edit
    after insert on conv_draft_versions
    for each row execute function kazsocial_audit_member_edit();
