-- 0043_own_words: where one person alone may approve, they may approve what they
-- wrote, after confirming the exact words a second time. An organisation of one
-- would otherwise be stuck. kazsocial_approval_block is unchanged: it still refuses
-- the request's own asker, so no chat card and no notice offers it.

alter table approval_decisions add column own_words boolean not null default false;

-- Null when p_member may approve their own request after that confirmation.
-- Never under a policy that asks for a second person, or for more than one yes,
-- and never while any other member may decide the request.
create function kazsocial_own_words_block(p_tenant uuid, p_member uuid, p_request uuid)
    returns text
    language plpgsql
    stable
    as $$
declare
    request record;
    account uuid;
    org_unit uuid;
begin
    select workspace_id, draft_id, policy_id, status, expires_at, requested_by, required_approvals
        into request
    from approval_requests
    where tenant_id = p_tenant and id = p_request;
    if not found or request.status <> 'pending'
        or (request.expires_at is not null and request.expires_at <= now())
    then
        return 'the request is closed';
    end if;
    if request.requested_by is distinct from p_member or request.draft_id is null then
        return 'not their own words';
    end if;
    if not kazsocial_member_active(p_tenant, p_member) then
        return 'the member is not active';
    end if;
    if request.required_approvals <> 1 or exists (
        select 1 from approval_policies p
        where p.tenant_id = p_tenant and p.id = request.policy_id and p.second_approver
    ) then
        return 'another person must approve';
    end if;
    account := kazsocial_draft_account(p_tenant, request.draft_id);
    org_unit := kazsocial_workspace_org_unit(p_tenant, request.workspace_id);
    if not (
        kazsocial_member_may(
            p_tenant, p_member, 'approval.decide', request.workspace_id, account, org_unit)
        or kazsocial_member_may(
            p_tenant, p_member, 'approval.edit_and_approve', request.workspace_id, account,
            org_unit)
    ) then
        return 'the member may not approve';
    end if;
    if exists (
        select 1 from kazsocial_member_ids(p_tenant) m
        where m.id <> p_member
          and kazsocial_approval_block(p_tenant, m.id, p_request) is null
    ) then
        return 'another member may approve';
    end if;
    return null;
end;
$$;

-- The guard of 0001, with the one way past "their own request".
create or replace function kazsocial_guard_approval_decision()
    returns trigger
    language plpgsql
    as $$
declare
    reason text;
    draft uuid;
    req_version integer;
    req_digest text;
    ws uuid;
    account uuid;
    org_unit uuid;
    requester uuid;
    author uuid;
    second boolean := false;
    policy uuid;
    own_right boolean;
begin
    if TG_OP = 'DELETE' then
        if pg_trigger_depth() = 1 then
            raise exception 'a decision cannot be deleted';
        end if;
        return OLD;
    end if;
    if TG_OP = 'UPDATE' then
        raise exception 'a decision cannot change';
    end if;
    reason := kazsocial_approval_block(NEW.tenant_id, NEW.decided_by, NEW.request_id);
    if reason is null then
        NEW.own_words := false;
    elsif not (
        NEW.own_words and NEW.channel = 'web' and NEW.decision = 'approve'
        and kazsocial_own_words_block(NEW.tenant_id, NEW.decided_by, NEW.request_id) is null
    ) then
        raise exception '%', reason;
    end if;
    select draft_id, draft_version, subject_digest, workspace_id, policy_id, requested_by
        into draft, req_version, req_digest, ws, policy, requester
    from approval_requests
    where tenant_id = NEW.tenant_id and id = NEW.request_id;
    if NEW.draft_version is not null and NEW.draft_version is distinct from req_version then
        raise exception 'the decision does not match the request';
    end if;
    if NEW.subject_digest <> '' and NEW.subject_digest is distinct from coalesce(req_digest, '') then
        raise exception 'the decision does not match the request';
    end if;
    if draft is not null then
        if req_version is distinct from kazsocial_draft_version(NEW.tenant_id, draft) then
            raise exception 'the decision does not match the request';
        end if;
    elsif coalesce(req_digest, '') = '' then
        raise exception 'the decision does not match the request';
    end if;
    if exists (
        select 1 from approval_decisions
        where tenant_id = NEW.tenant_id
          and request_id = NEW.request_id
          and decided_by = NEW.decided_by
    ) then
        raise exception 'an approval is accepted once';
    end if;
    NEW.draft_version := req_version;
    NEW.subject_digest := coalesce(req_digest, '');
    NEW.decided_at := now();
    if policy is not null then
        select p.account_id, p.second_approver into account, second
        from approval_policies p
        where p.tenant_id = NEW.tenant_id and p.id = policy;
    end if;
    if draft is not null then
        author := kazsocial_draft_author(NEW.tenant_id, draft);
        account := kazsocial_draft_account(NEW.tenant_id, draft);
    end if;
    org_unit := kazsocial_workspace_org_unit(NEW.tenant_id, ws);
    own_right := kazsocial_member_may(
            NEW.tenant_id, NEW.decided_by, 'approval.decide', ws, account, org_unit)
        or kazsocial_member_may(
            NEW.tenant_id, NEW.decided_by, 'approval.edit_and_approve', ws, account, org_unit);
    if own_right then
        NEW.delegated_from := null;
    else
        NEW.delegated_from := kazsocial_approval_lender(
            NEW.tenant_id, NEW.decided_by, ws, account, org_unit,
            requester, author, coalesce(second, false));
    end if;
    return NEW;
end;
$$;

create or replace function kazsocial_audit_approval_decision()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_audit_append(
        NEW.tenant_id, 'member', NEW.decided_by,
        (select workspace_id from approval_requests
         where tenant_id = NEW.tenant_id and id = NEW.request_id),
        case when NEW.own_words then 'approval.approve_own_words'
             else 'approval.' || NEW.decision end,
        'approval_request', NEW.request_id::text,
        jsonb_build_object('channel', NEW.channel, 'draft_version', NEW.draft_version), null);
    return NEW;
end;
$$;
