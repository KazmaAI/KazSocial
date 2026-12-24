-- 0001_governor: Approvals: policies, requests, decisions, delegations and the stop-all switches.

-- Which actions need whose approval.
create table approval_policies (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    account_id uuid,
    action text not null,
    name text,
    required_approvals integer not null default 1 check (required_approvals >= 0),
    required_role_ids uuid[] not null default '{}',
    second_approver boolean not null default false,
    distinct_approvers boolean not null default true,
    auto_approve jsonb,
    expires_after_s integer not null default 86400,
    active boolean not null default true,
    priority integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id)
);
create index approval_policies_tenant_idx on approval_policies (tenant_id, created_at);
create index approval_policies_action_active_idx on approval_policies (tenant_id, action, active);
create trigger approval_policies_touch before update on approval_policies
    for each row execute function kazsocial_touch_updated_at();
alter table approval_policies enable row level security;
alter table approval_policies force row level security;
create policy approval_policies_tenant on approval_policies using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Requests for approval and their state.
create table approval_requests (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    policy_id uuid,
    workspace_id uuid not null,
    subject_type text not null check (subject_type in ('draft', 'thread', 'action', 'tool_call', 'campaign')),
    subject_id uuid not null,
    draft_id uuid,
    requested_by_kind text not null check (requested_by_kind in ('member', 'agent', 'schedule', 'api')),
    requested_by uuid,
    status text not null default 'pending' check (status in (
        'pending', 'approved', 'rejected', 'changes_requested', 'expired',
        'escalated', 'cancelled', 'superseded')),
    required_approvals integer not null default 1,
    approvals_count integer not null default 0,
    expires_at timestamptz,
    decided_at timestamptz,
    summary text,
    subject_digest text not null default '',
    draft_version integer,
    executed_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    draft_key text generated always as (coalesce(draft_id::text, '')) stored,
    unique (tenant_id, id),
    unique (tenant_id, id, draft_key),
    foreign key (tenant_id, policy_id) references approval_policies (tenant_id, id) on delete set null (policy_id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, draft_id) references conv_drafts (tenant_id, id) on delete set null (draft_id),
    foreign key (tenant_id, requested_by) references members (tenant_id, id) on delete set null (requested_by)
);
create index approval_requests_tenant_idx on approval_requests (tenant_id, created_at);
create index approval_requests_status_expires_at_idx on approval_requests (tenant_id, status, expires_at);
create index approval_requests_subject_type_subject_id_idx on approval_requests (tenant_id, subject_type, subject_id);
create trigger approval_requests_touch before update on approval_requests
    for each row execute function kazsocial_touch_updated_at();
alter table approval_requests enable row level security;
alter table approval_requests force row level security;
create policy approval_requests_tenant on approval_requests using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Comments reviewers leave on a draft under approval, on all of it or on a span of it.
create table draft_comments (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    request_id uuid not null,
    author_member_id uuid not null,
    body text not null,
    span_start integer check (span_start >= 0),
    span_end integer,
    resolved boolean not null default false,
    resolved_by uuid,
    resolved_at timestamptz,
    edited_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check ((span_start is null) = (span_end is null)),
    check (span_end is null or span_end >= span_start),
    unique (tenant_id, id),
    foreign key (tenant_id, request_id) references approval_requests (tenant_id, id) on delete cascade,
    foreign key (tenant_id, author_member_id) references members (tenant_id, id) on delete restrict,
    foreign key (tenant_id, resolved_by) references members (tenant_id, id) on delete set null (resolved_by)
);
create index draft_comments_tenant_idx on draft_comments (tenant_id, created_at);
create index draft_comments_request_id_created_at_idx on draft_comments (tenant_id, request_id, created_at);
create trigger draft_comments_touch before update on draft_comments
    for each row execute function kazsocial_touch_updated_at();
alter table draft_comments enable row level security;
alter table draft_comments force row level security;
create policy draft_comments_tenant on draft_comments using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Each decision, and the channel it came from (only the approver's own).
create table approval_decisions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    request_id uuid not null,
    decided_by uuid not null,
    decision text not null check (decision in (
        'approve', 'reject', 'request_changes', 'edit_and_approve', 'abstain')),
    channel text not null,
    channel_message_id uuid,
    comment text,
    decided_at timestamptz not null default now(),
    delegated_from uuid,
    draft_version integer,
    subject_digest text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, request_id, decided_by),
    unique (tenant_id, id),
    foreign key (tenant_id, request_id) references approval_requests (tenant_id, id) on delete cascade,
    foreign key (tenant_id, decided_by) references members (tenant_id, id) on delete restrict,
    foreign key (tenant_id, delegated_from) references members (tenant_id, id) on delete set null (delegated_from)
);
create index approval_decisions_tenant_idx on approval_decisions (tenant_id, created_at);
create trigger approval_decisions_touch before update on approval_decisions
    for each row execute function kazsocial_touch_updated_at();
alter table approval_decisions enable row level security;
alter table approval_decisions force row level security;
create policy approval_decisions_tenant on approval_decisions using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- A member's roles lent to another for a period.
create table delegations (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    from_member_id uuid not null,
    to_member_id uuid not null,
    role_id uuid,
    workspace_id uuid,
    starts_at timestamptz not null,
    ends_at timestamptz not null,
    reason text,
    revoked_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check (from_member_id <> to_member_id),
    check (ends_at > starts_at),
    unique (tenant_id, id),
    foreign key (tenant_id, from_member_id) references members (tenant_id, id) on delete restrict,
    foreign key (tenant_id, to_member_id) references members (tenant_id, id) on delete restrict,
    foreign key (tenant_id, role_id) references roles (tenant_id, id) on delete set null (role_id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index delegations_tenant_idx on delegations (tenant_id, created_at);
create index delegations_to_member_id_ends_at_idx on delegations (tenant_id, to_member_id, ends_at);
create trigger delegations_touch before update on delegations
    for each row execute function kazsocial_touch_updated_at();
alter table delegations enable row level security;
alter table delegations force row level security;
create policy delegations_tenant on delegations using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Stop-all switches: checked before every outward action.
create table kill_switches (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    scope text not null check (scope in (
        'tenant', 'workspace', 'account', 'action_type', 'autonomous')),
    scope_id uuid not null,
    engaged boolean not null default false,
    reason text,
    engaged_by uuid,
    engaged_at timestamptz,
    released_by uuid,
    released_at timestamptz,
    via text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, scope, scope_id),
    unique (tenant_id, id),
    foreign key (tenant_id, engaged_by) references members (tenant_id, id) on delete set null (engaged_by),
    foreign key (tenant_id, released_by) references members (tenant_id, id) on delete set null (released_by)
);
create index kill_switches_tenant_idx on kill_switches (tenant_id, created_at);
create trigger kill_switches_touch before update on kill_switches
    for each row execute function kazsocial_touch_updated_at();
alter table kill_switches enable row level security;
alter table kill_switches force row level security;
create policy kill_switches_tenant on kill_switches using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The member who lent the role this decision uses, or null.
-- The lender must be active and hold that role now, unexpired, with no
-- condition that cannot be evaluated, in a scope that covers this request.
-- The delegation's workspace can only narrow that hold: null does not widen
-- a scoped grant, and a set workspace must be this request's workspace.
-- A lent role cannot be lent again, because the hold is a member_roles row.
-- The requester, and the author when second_approver is set, cannot be the
-- lender: a member cannot approve their own request by lending the role.
create function kazsocial_approval_lender(
    p_tenant uuid, p_member uuid, p_workspace uuid, p_account uuid, p_org_unit uuid,
    p_requester uuid, p_author uuid, p_second boolean)
    returns uuid
    language sql
    stable
    as $$
    select d.from_member_id
    from delegations d
    where d.tenant_id = p_tenant
      and d.to_member_id = p_member
      and d.role_id is not null
      and d.revoked_at is null
      and d.starts_at <= now()
      and now() < d.ends_at
      and (d.workspace_id is null or d.workspace_id = p_workspace)
      and d.from_member_id is distinct from p_requester
      and not (coalesce(p_second, false) and d.from_member_id = p_author)
      and kazsocial_member_holds_role(
          d.tenant_id, d.from_member_id, d.role_id, p_workspace, p_account, p_org_unit)
      and (kazsocial_role_may(d.tenant_id, d.role_id, 'approval.decide')
           or kazsocial_role_may(d.tenant_id, d.role_id, 'approval.edit_and_approve'))
    order by d.ends_at desc, d.id
    limit 1;
$$;

-- Null when the member may decide this request now. Otherwise a reason.
-- Own request: requested_by is this member (error.self_approval).
-- When the policy sets second_approver, the draft's author cannot decide either
-- (four eyes: never the author alone). The same two rules apply to the lender.
-- distinct_approvers is not read: one member already counts once.
-- The account is the draft's account when the request names a draft, otherwise
-- the policy's account. An org-unit grant matches the workspace's org unit only.
create function kazsocial_approval_block(p_tenant uuid, p_member uuid, p_request uuid)
    returns text
    language plpgsql
    stable
    as $$
declare
    ws uuid;
    draft uuid;
    policy uuid;
    req_status text;
    req_expires timestamptz;
    requester uuid;
    account uuid;
    org_unit uuid;
    author uuid;
    second boolean := false;
    own_right boolean;
    lender uuid;
begin
    select workspace_id, draft_id, policy_id, status, expires_at, requested_by
        into ws, draft, policy, req_status, req_expires, requester
    from approval_requests
    where tenant_id = p_tenant and id = p_request;
    if not found then
        return 'the request is closed';
    end if;
    if not kazsocial_member_active(p_tenant, p_member) then
        return 'the member is not active';
    end if;
    if requester = p_member then
        return 'the member may not approve their own request';
    end if;
    if policy is not null then
        select p.account_id, p.second_approver into account, second
        from approval_policies p
        where p.tenant_id = p_tenant and p.id = policy;
    end if;
    if draft is not null then
        author := kazsocial_draft_author(p_tenant, draft);
        account := kazsocial_draft_account(p_tenant, draft);
    end if;
    if coalesce(second, false) and author = p_member then
        return 'the member may not approve their own request';
    end if;
    org_unit := kazsocial_workspace_org_unit(p_tenant, ws);
    own_right := kazsocial_member_may(p_tenant, p_member, 'approval.decide', ws, account, org_unit)
        or kazsocial_member_may(
            p_tenant, p_member, 'approval.edit_and_approve', ws, account, org_unit);
    lender := kazsocial_approval_lender(
        p_tenant, p_member, ws, account, org_unit, requester, author, coalesce(second, false));
    if not own_right and lender is null then
        if exists (
            select 1
            from delegations d
            where d.tenant_id = p_tenant
              and d.to_member_id = p_member
              and d.role_id is not null
              and d.revoked_at is null
              and d.starts_at <= now()
              and now() < d.ends_at
              and (d.workspace_id is null or d.workspace_id = ws)
              and kazsocial_member_holds_role(
                  d.tenant_id, d.from_member_id, d.role_id, ws, account, org_unit)
              and (kazsocial_role_may(d.tenant_id, d.role_id, 'approval.decide')
                   or kazsocial_role_may(d.tenant_id, d.role_id, 'approval.edit_and_approve'))
              and (d.from_member_id = requester
                   or (coalesce(second, false) and d.from_member_id = author))
        ) then
            return 'the member may not approve their own request';
        end if;
        return 'the member may not approve';
    end if;
    if req_status <> 'pending' then
        return 'the request is closed';
    end if;
    if req_expires is not null and req_expires <= now() then
        return 'the request has expired';
    end if;
    return null;
end;
$$;

-- The fingerprint stored on the request. Empty when the subject cannot be compared.
create function kazsocial_request_digest(p_tenant uuid, p_request uuid)
    returns text
    language sql
    stable
    as $$
    select subject_digest from approval_requests
    where tenant_id = p_tenant and id = p_request;
$$;

-- True when the request names a draft. False when it does not, or the row is gone.
create function kazsocial_request_has_draft(p_tenant uuid, p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select coalesce(
        (select draft_id is not null from approval_requests
         where tenant_id = p_tenant and id = p_request),
        false);
$$;

-- The request holds the draft version, or the digest, it asks about.
-- A pending or approved request that has not been executed becomes superseded
-- when that subject changes, and the old version or digest stays. An executed
-- request is left. Filling an empty digest is not a change. A new request is
-- needed for the new text. A draft request must name the live version.
create function kazsocial_bind_approval_request()
    returns trigger
    language plpgsql
    as $$
declare
    live integer;
begin
    if TG_OP = 'INSERT' and NEW.draft_id is not null then
        live := kazsocial_draft_version(NEW.tenant_id, NEW.draft_id);
        if NEW.draft_version is null then
            NEW.draft_version := live;
        elsif NEW.draft_version is distinct from live then
            raise exception 'the request does not match the draft';
        end if;
    end if;
    if TG_OP = 'UPDATE'
       and OLD.executed_at is null
       and OLD.status in ('pending', 'approved') then
        if OLD.draft_id is not null and (
            NEW.draft_id is distinct from OLD.draft_id
            or NEW.draft_version is distinct from OLD.draft_version) then
            NEW.status := 'superseded';
            NEW.draft_id := OLD.draft_id;
            NEW.draft_version := OLD.draft_version;
            NEW.subject_digest := OLD.subject_digest;
        elsif OLD.draft_id is null
              and OLD.subject_digest <> ''
              and NEW.subject_digest is distinct from OLD.subject_digest then
            NEW.status := 'superseded';
            NEW.subject_digest := OLD.subject_digest;
        end if;
    end if;
    return NEW;
end;
$$;

create trigger approval_requests_bind
    before insert or update on approval_requests
    for each row execute function kazsocial_bind_approval_request();

-- A new draft version supersedes requests that asked about the old one.
create function kazsocial_supersede_on_draft()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.current_version is distinct from OLD.current_version then
        update approval_requests
            set status = 'superseded'
            where tenant_id = NEW.tenant_id
              and draft_id = NEW.id
              and status in ('pending', 'approved')
              and executed_at is null
              and draft_version is distinct from NEW.current_version;
    end if;
    return NEW;
end;
$$;

create trigger conv_drafts_supersede_requests
    after update of current_version on conv_drafts
    for each row execute function kazsocial_supersede_on_draft();

-- True only when this approved request still names the live text and has not
-- been executed. Governor.permit is the only issuer of a permit, and it refuses
-- unless this is true. Always true or false.
create function kazsocial_request_permits(p_tenant uuid, p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from approval_requests r
        where r.tenant_id = p_tenant
          and r.id = p_request
          and r.status = 'approved'
          and r.executed_at is null
          and (
              (r.draft_id is not null
               and r.draft_version is not null
               and r.draft_version = kazsocial_draft_version(r.tenant_id, r.draft_id))
              or (r.draft_id is null and r.subject_digest <> '')
          )
    );
$$;

-- Every road into approval_decisions is held to one rule: the member may
-- decide, the version or digest is the request's, and the member decides once.
-- The database sets decided_at and delegated_from. A decision does not change.
create function kazsocial_guard_approval_decision()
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
    if reason is not null then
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

create trigger approval_decisions_guard
    before insert or update or delete on approval_decisions
    for each row execute function kazsocial_guard_approval_decision();
