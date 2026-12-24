-- 0002_policies: the governor's rules, moved from the legacy 0010_behaviour (docs/08-modules.md):
-- subject policies, escalation rules and escalations, engagement rules, posting caps, crisis mode,
-- quiet hours and blackout periods; and tool policies, from the legacy 0011_models_agent. A
-- holding template is behaviour's, a higher module, so its column keeps no foreign key:
-- references only point down.

-- Subjects allowed, handled with care, or forbidden.
create table subject_policies (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    subject text not null,
    subject_folded text not null,
    level text not null check (level in ('allowed', 'careful', 'forbidden')),
    reason text,
    terms text[] not null default '{}',
    note_en text,
    note_ar text,
    applies_to_incoming boolean not null default true,
    applies_to_outgoing boolean not null default true,
    archived boolean not null default false,
    applies_to text[] not null default '{post,reply,dm}',
    escalate_to_role_id uuid,
    declared_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, workspace_id, subject_folded),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, escalate_to_role_id) references roles (tenant_id, id) on delete set null (escalate_to_role_id),
    foreign key (tenant_id, declared_by) references members (tenant_id, id) on delete set null (declared_by)
);
create index subject_policies_tenant_idx on subject_policies (tenant_id, created_at);
create trigger subject_policies_touch before update on subject_policies
    for each row execute function kazsocial_touch_updated_at();
alter table subject_policies enable row level security;
alter table subject_policies force row level security;
create policy subject_policies_tenant on subject_policies using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- When something goes to a person.
create table escalation_rules (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    name text not null,
    trigger text not null check (trigger in ('complaint', 'legal', 'crisis', 'vip', 'threat', 'self_harm', 'media_inquiry', 'official_inquiry', 'data_request', 'repeated_contact', 'sentiment_spike', 'no_answer')),
    condition jsonb not null,
    target_role_id uuid,
    target_member_id uuid,
    channel text,
    priority text not null default 'normal' check (priority in ('low', 'normal', 'high', 'urgent')),
    active boolean not null default true,
    hold_reply boolean not null default true,
    respond_within_minutes integer check (respond_within_minutes > 0),
    holding_template_id uuid,
    archived boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, target_role_id) references roles (tenant_id, id) on delete set null (target_role_id),
    foreign key (tenant_id, target_member_id) references members (tenant_id, id) on delete set null (target_member_id)
);
create index escalation_rules_tenant_idx on escalation_rules (tenant_id, created_at);
create trigger escalation_rules_touch before update on escalation_rules
    for each row execute function kazsocial_touch_updated_at();
alter table escalation_rules enable row level security;
alter table escalation_rules force row level security;
create policy escalation_rules_tenant on escalation_rules using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Escalations raised, with their state.
create table escalations (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    account_id uuid,
    rule_id uuid,
    trigger text not null check (trigger in ('complaint', 'legal', 'crisis', 'vip', 'threat', 'self_harm', 'media_inquiry', 'official_inquiry', 'data_request', 'repeated_contact', 'sentiment_spike', 'no_answer')),
    state text not null default 'open' check (state in ('open', 'acknowledged', 'resolved', 'dismissed')),
    reason text not null,
    person_id uuid,
    interaction_id uuid,
    assignee_member_id uuid,
    raised_at timestamptz not null default now(),
    acknowledged_at timestamptz,
    resolved_at timestamptz,
    resolved_by uuid,
    resolution text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id),
    foreign key (tenant_id, rule_id) references escalation_rules (tenant_id, id) on delete set null (rule_id),
    foreign key (tenant_id, assignee_member_id) references members (tenant_id, id) on delete set null (assignee_member_id),
    foreign key (tenant_id, resolved_by) references members (tenant_id, id) on delete set null (resolved_by),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, interaction_id) references conv_interactions (tenant_id, id) on delete set null (interaction_id)
);
create index escalations_tenant_idx on escalations (tenant_id, created_at);
create index escalations_state_raised_at_idx on escalations (tenant_id, state, raised_at);
create index escalations_assignee_member_id_state_idx on escalations (tenant_id, assignee_member_id, state);
create trigger escalations_touch before update on escalations
    for each row execute function kazsocial_touch_updated_at();
alter table escalations enable row level security;
alter table escalations force row level security;
create policy escalations_tenant on escalations using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Who each account answers at all.
create table engagement_rules (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    verified_only boolean not null default false,
    min_followers integer not null default 0,
    min_account_age_days integer not null default 0,
    ignore_suspected_bots boolean not null default true,
    languages text[] not null default '{}',
    max_replies_per_person_per_day integer,
    answer_replies_to_replies boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index engagement_rules_tenant_idx on engagement_rules (tenant_id, created_at);
create trigger engagement_rules_touch before update on engagement_rules
    for each row execute function kazsocial_touch_updated_at();
alter table engagement_rules enable row level security;
alter table engagement_rules force row level security;
create policy engagement_rules_tenant on engagement_rules using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- How often each account may post, reply and send.
create table posting_caps (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    posts_per_hour integer,
    posts_per_day integer,
    replies_per_hour integer,
    replies_per_day integer,
    dms_per_day integer,
    min_gap_minutes integer not null default 0 check (min_gap_minutes >= 0),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index posting_caps_tenant_idx on posting_caps (tenant_id, created_at);
create trigger posting_caps_touch before update on posting_caps
    for each row execute function kazsocial_touch_updated_at();
alter table posting_caps enable row level security;
alter table posting_caps force row level security;
create policy posting_caps_tenant on posting_caps using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The crisis level of each workspace: watch (every reply approved) or active (holding statements).
create table crisis_modes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    level text not null default 'none' check (level in ('none', 'watch', 'active')),
    since timestamptz,
    declared_by uuid,
    holding_template_id uuid,
    note text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, workspace_id),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete cascade,
    foreign key (tenant_id, declared_by) references members (tenant_id, id) on delete set null (declared_by)
);
create index crisis_modes_tenant_idx on crisis_modes (tenant_id, created_at);
create trigger crisis_modes_touch before update on crisis_modes
    for each row execute function kazsocial_touch_updated_at();
alter table crisis_modes enable row level security;
alter table crisis_modes force row level security;
create policy crisis_modes_tenant on crisis_modes using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Local hours when nothing is posted.
create table quiet_hours (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    account_id uuid,
    timezone text not null,
    weekdays smallint[] not null default '{0,1,2,3,4,5,6}',
    starts_at_local time not null,
    ends_at_local time not null,
    action text not null default 'hold' check (action in ('hold', 'draft_only', 'skip')),
    archived boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id)
);
create index quiet_hours_tenant_idx on quiet_hours (tenant_id, created_at);
create trigger quiet_hours_touch before update on quiet_hours
    for each row execute function kazsocial_touch_updated_at();
alter table quiet_hours enable row level security;
alter table quiet_hours force row level security;
create policy quiet_hours_tenant on quiet_hours using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Periods with no posting (mourning, crises, elections), for the organisation or a workspace.
create table blackout_periods (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    account_id uuid,
    name text not null,
    reason text not null default 'custom' check (reason in ('national_mourning', 'sensitive_date', 'election_silence', 'crisis', 'custom')),
    note_en text,
    note_ar text,
    account_ids uuid[] not null default '{}',
    starts_at timestamptz not null,
    ends_at timestamptz not null,
    allow_essential boolean not null default true,
    archived boolean not null default false,
    calendar_id uuid,
    scope text not null default 'all' check (scope in ('all', 'posts', 'replies', 'dms')),
    created_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check (ends_at > starts_at),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id),
    foreign key (tenant_id, calendar_id) references calendars (tenant_id, id) on delete set null (calendar_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index blackout_periods_tenant_idx on blackout_periods (tenant_id, created_at);
create index blackout_periods_starts_at_ends_at_idx on blackout_periods (tenant_id, starts_at, ends_at);
create trigger blackout_periods_touch before update on blackout_periods
    for each row execute function kazsocial_touch_updated_at();
alter table blackout_periods enable row level security;
alter table blackout_periods force row level security;
create policy blackout_periods_tenant on blackout_periods using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The tier of each tool.
create table tool_policies (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    tool text not null,
    tier text not null default 'gated' check (tier in ('safe', 'gated', 'danger')),
    decision text not null default 'deny' check (decision in ('allow', 'ask', 'deny')),
    account_id uuid,
    max_calls_per_run integer check (max_calls_per_run > 0),
    approver_role text,
    rate_limit_per_hour integer,
    applies_to_role_ids uuid[] not null default '{}',
    notes text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index tool_policies_tenant_idx on tool_policies (tenant_id, created_at);
create unique index tool_policies_tool_idx on tool_policies (tenant_id, tool, coalesce(workspace_id, '00000000-0000-0000-0000-000000000000'::uuid));
create trigger tool_policies_touch before update on tool_policies
    for each row execute function kazsocial_touch_updated_at();
alter table tool_policies enable row level security;
alter table tool_policies force row level security;
create policy tool_policies_tenant on tool_policies using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
