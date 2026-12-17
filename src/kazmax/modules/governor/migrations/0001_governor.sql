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
    for each row execute function kazmax_touch_updated_at();
alter table approval_policies enable row level security;
alter table approval_policies force row level security;
create policy approval_policies_tenant on approval_policies using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    status text not null default 'pending' check (status in ('pending', 'approved', 'rejected', 'expired', 'cancelled')),
    required_approvals integer not null default 1,
    approvals_count integer not null default 0,
    expires_at timestamptz,
    decided_at timestamptz,
    summary text,
    subject_digest text not null default '',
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
    for each row execute function kazmax_touch_updated_at();
alter table approval_requests enable row level security;
alter table approval_requests force row level security;
create policy approval_requests_tenant on approval_requests using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table draft_comments enable row level security;
alter table draft_comments force row level security;
create policy draft_comments_tenant on draft_comments using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Each decision, and the channel it came from (only the approver's own).
create table approval_decisions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    request_id uuid not null,
    decided_by uuid not null,
    decision text not null check (decision in ('approve', 'reject', 'request_changes')),
    channel text not null,
    channel_message_id uuid,
    comment text,
    decided_at timestamptz not null default now(),
    delegated_from uuid,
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
    for each row execute function kazmax_touch_updated_at();
alter table approval_decisions enable row level security;
alter table approval_decisions force row level security;
create policy approval_decisions_tenant on approval_decisions using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table delegations enable row level security;
alter table delegations force row level security;
create policy delegations_tenant on delegations using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Stop-all switches: checked before every outward action.
create table kill_switches (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    scope text not null check (scope in ('tenant', 'workspace', 'account', 'channel')),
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
    for each row execute function kazmax_touch_updated_at();
alter table kill_switches enable row level security;
alter table kill_switches force row level security;
create policy kill_switches_tenant on kill_switches using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- A lent role counts only while the delegation is in force and not revoked.
-- A null role cannot be evaluated and does not count. The workspace on the
-- delegation is its only scope: null covers every workspace. Tenancy does not
-- read this table, so the check lives here.
create function kazmax_delegated_approval(p_tenant uuid, p_member uuid, p_workspace uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from delegations d
        where d.tenant_id = p_tenant
          and d.to_member_id = p_member
          and d.role_id is not null
          and d.revoked_at is null
          and d.starts_at <= now()
          and now() < d.ends_at
          and (d.workspace_id is null or d.workspace_id = p_workspace)
          and (kazmax_role_may(d.tenant_id, d.role_id, 'approval.decide')
               or kazmax_role_may(d.tenant_id, d.role_id, 'approval.edit_and_approve'))
    );
$$;

-- Null when the member may decide this request now. Otherwise a reason.
-- Own request: requested_by is this member (error.self_approval).
-- When the policy sets second_approver, the draft's author cannot decide either
-- (four eyes: never the author alone). distinct_approvers is not read: one member
-- already counts once, on approval_decisions and on the card.
-- The account is the draft's account when the request names a draft, otherwise
-- the policy's account. An org-unit grant matches the workspace's org unit only.
create function kazmax_approval_block(p_tenant uuid, p_member uuid, p_request uuid)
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
begin
    select workspace_id, draft_id, policy_id, status, expires_at, requested_by
        into ws, draft, policy, req_status, req_expires, requester
    from approval_requests
    where tenant_id = p_tenant and id = p_request;
    if not found then
        return 'the request is closed';
    end if;
    if not kazmax_member_active(p_tenant, p_member) then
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
        author := kazmax_draft_author(p_tenant, draft);
        account := kazmax_draft_account(p_tenant, draft);
    end if;
    if coalesce(second, false) and author = p_member then
        return 'the member may not approve their own request';
    end if;
    org_unit := kazmax_workspace_org_unit(p_tenant, ws);
    if not (kazmax_member_may(p_tenant, p_member, 'approval.decide', ws, account, org_unit)
            or kazmax_member_may(
                p_tenant, p_member, 'approval.edit_and_approve', ws, account, org_unit)
            or kazmax_delegated_approval(p_tenant, p_member, ws)) then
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
create function kazmax_request_digest(p_tenant uuid, p_request uuid)
    returns text
    language sql
    stable
    as $$
    select subject_digest from approval_requests
    where tenant_id = p_tenant and id = p_request;
$$;

-- True when the request names a draft. False when it does not, or the row is gone.
create function kazmax_request_has_draft(p_tenant uuid, p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select coalesce(
        (select draft_id is not null from approval_requests
         where tenant_id = p_tenant and id = p_request),
        false);
$$;
