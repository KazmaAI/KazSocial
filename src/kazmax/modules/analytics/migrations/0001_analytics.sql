-- 0001_analytics: Roll-ups, report definitions, report schedules and saved views.
-- account_id is a connected account on any network. Shared metrics only.
-- x_quota_used is not a column value here; step 6 registers it on the X module.

-- Pre-computed metrics per period.
create table analytics_rollups (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    account_id uuid,
    metric text not null check (metric in ('impressions', 'engagements', 'engagement_rate', 'likes', 'replies', 'reposts', 'quotes', 'bookmarks', 'profile_visits', 'link_clicks', 'video_views', 'followers', 'follower_growth', 'mentions', 'response_time', 'response_rate', 'approval_time', 'sentiment_score', 'share_of_voice', 'drafts_created', 'drafts_approved', 'drafts_edited', 'drafts_rejected', 'escalations', 'moderation_flags', 'model_cost')),
    granularity text not null check (granularity in ('hour', 'day', 'week', 'month', 'quarter', 'year')),
    bucket_start timestamptz not null,
    dimensions jsonb not null default '{}',
    dimensions_key text not null default '',
    value numeric not null,
    computed_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, metric, granularity, bucket_start, dimensions_key),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id)
);
create index analytics_rollups_tenant_idx on analytics_rollups (tenant_id, created_at);
create trigger analytics_rollups_touch before update on analytics_rollups
    for each row execute function kazmax_touch_updated_at();
alter table analytics_rollups enable row level security;
alter table analytics_rollups force row level security;
create policy analytics_rollups_tenant on analytics_rollups using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Report definitions.
create table reports (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    name text not null,
    kind text not null check (kind in ('post_performance', 'engagement', 'follower_growth', 'response_times', 'approval_times', 'sentiment', 'topics', 'share_of_voice', 'campaign', 'best_time_to_post', 'model_spend', 'moderation', 'escalations', 'executive_summary')),
    definition jsonb not null default '{}',
    language text not null default 'both' check (language in ('en', 'ar', 'both')),
    owner_member_id uuid,
    shared boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, owner_member_id) references members (tenant_id, id) on delete set null (owner_member_id)
);
create index reports_tenant_idx on reports (tenant_id, created_at);
create trigger reports_touch before update on reports
    for each row execute function kazmax_touch_updated_at();
alter table reports enable row level security;
alter table reports force row level security;
create policy reports_tenant on reports using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- When reports are sent, and to whom.
create table report_schedules (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    report_id uuid not null,
    schedule_id uuid,
    cadence text not null check (cadence in ('daily', 'weekly', 'monthly', 'quarterly')),
    format text not null check (format in ('csv', 'xlsx', 'json', 'pdf')),
    recipients jsonb not null default '[]',
    channel text,
    last_sent_at timestamptz,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, report_id) references reports (tenant_id, id) on delete cascade,
    foreign key (tenant_id, schedule_id) references schedules (tenant_id, id) on delete set null (schedule_id)
);
create index report_schedules_tenant_idx on report_schedules (tenant_id, created_at);
create trigger report_schedules_touch before update on report_schedules
    for each row execute function kazmax_touch_updated_at();
alter table report_schedules enable row level security;
alter table report_schedules force row level security;
create policy report_schedules_tenant on report_schedules using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Filters a member saved on a page.
create table saved_views (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    member_id uuid not null,
    page text not null,
    name text not null,
    filters jsonb not null default '{}',
    shared boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, member_id, page, name),
    unique (tenant_id, id),
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete cascade
);
create index saved_views_tenant_idx on saved_views (tenant_id, created_at);
create trigger saved_views_touch before update on saved_views
    for each row execute function kazmax_touch_updated_at();
alter table saved_views enable row level security;
alter table saved_views force row level security;
create policy saved_views_tenant on saved_views using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
