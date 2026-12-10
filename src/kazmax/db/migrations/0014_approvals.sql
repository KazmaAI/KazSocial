-- 0014_approvals: Approvals: policies, requests, decisions, delegations and the stop-all switches.

-- Which actions need whose approval.
create table approval_policies (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    x_account_id uuid,
    action text not null check (action in ('post', 'reply', 'quote', 'repost', 'dm', 'delete', 'thread', 'profile_change', 'list_change', 'follow', 'like')),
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
    foreign key (tenant_id, x_account_id) references x_accounts (tenant_id, id) on delete set null (x_account_id)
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
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, policy_id) references approval_policies (tenant_id, id) on delete set null (policy_id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, draft_id) references x_drafts (tenant_id, id) on delete set null (draft_id),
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
    scope text not null check (scope in ('tenant', 'workspace', 'x_account', 'channel')),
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
