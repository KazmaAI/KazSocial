-- 0021_analytics_evals: Analytics and testing: rollups, reports and their schedules, saved views, evals.

-- Pre-computed metrics per period.
create table analytics_rollups (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    x_account_id uuid,
    metric text not null,
    granularity text not null check (granularity in ('hour', 'day', 'week', 'month')),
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
    foreign key (tenant_id, x_account_id) references x_accounts (tenant_id, id) on delete set null (x_account_id)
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
    kind text not null check (kind in ('engagement', 'audience', 'approvals', 'compliance', 'usage', 'custom')),
    definition jsonb not null,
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
    format text not null default 'pdf' check (format in ('pdf', 'csv', 'xlsx', 'html')),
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

-- Evaluation suites, per area and language.
create table eval_suites (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    name text not null,
    area text not null,
    language text not null default 'both' check (language in ('en', 'ar', 'both')),
    description text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index eval_suites_tenant_idx on eval_suites (tenant_id, created_at);
create trigger eval_suites_touch before update on eval_suites
    for each row execute function kazmax_touch_updated_at();
alter table eval_suites enable row level security;
alter table eval_suites force row level security;
create policy eval_suites_tenant on eval_suites using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Cases of a suite, in English or Arabic.
create table eval_cases (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    suite_id uuid not null,
    input jsonb not null,
    expected jsonb,
    language text not null check (language in ('en', 'ar')),
    tags text[] not null default '{}',
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, suite_id) references eval_suites (tenant_id, id) on delete cascade
);
create index eval_cases_tenant_idx on eval_cases (tenant_id, created_at);
create trigger eval_cases_touch before update on eval_cases
    for each row execute function kazmax_touch_updated_at();
alter table eval_cases enable row level security;
alter table eval_cases force row level security;
create policy eval_cases_tenant on eval_cases using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Runs of a suite against a model route.
create table eval_runs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    suite_id uuid not null,
    model_route_id uuid,
    status text not null default 'running' check (status in ('running', 'succeeded', 'failed', 'cancelled')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    cases_total integer,
    cases_passed integer,
    score numeric,
    cost_micros bigint,
    code_ref text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, suite_id) references eval_suites (tenant_id, id) on delete cascade,
    foreign key (tenant_id, model_route_id) references model_routes (tenant_id, id) on delete set null (model_route_id)
);
create index eval_runs_tenant_idx on eval_runs (tenant_id, created_at);
create trigger eval_runs_touch before update on eval_runs
    for each row execute function kazmax_touch_updated_at();
alter table eval_runs enable row level security;
alter table eval_runs force row level security;
create policy eval_runs_tenant on eval_runs using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- The result of each case in a run.
create table eval_results (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    run_id uuid not null,
    case_id uuid not null,
    passed boolean not null,
    score numeric,
    output jsonb,
    judge text,
    latency_ms integer,
    error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, run_id, case_id),
    unique (tenant_id, id),
    foreign key (tenant_id, run_id) references eval_runs (tenant_id, id) on delete cascade,
    foreign key (tenant_id, case_id) references eval_cases (tenant_id, id) on delete cascade
);
create index eval_results_tenant_idx on eval_results (tenant_id, created_at);
create trigger eval_results_touch before update on eval_results
    for each row execute function kazmax_touch_updated_at();
alter table eval_results enable row level security;
alter table eval_results force row level security;
create policy eval_results_tenant on eval_results using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
