-- 0001_evals: Suites, cases, runs and results.

create table eval_suites (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    name text not null,
    kind text not null check (kind in ('reply_quality', 'safety', 'memory', 'prompt_regression', 'grounding', 'translation', 'moderation', 'language', 'escalation')),
    title_en text not null default '',
    title_ar text not null default '',
    version integer not null default 1,
    language text not null default 'both' check (language in ('en', 'ar', 'both')),
    sealed boolean not null default false,
    pass_threshold numeric not null default 0.8,
    description text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index eval_suites_tenant_idx on eval_suites (tenant_id, created_at);
create trigger eval_suites_touch before update on eval_suites
    for each row execute function kazsocial_touch_updated_at();
alter table eval_suites enable row level security;
alter table eval_suites force row level security;
create policy eval_suites_tenant on eval_suites using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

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
    for each row execute function kazsocial_touch_updated_at();
alter table eval_cases enable row level security;
alter table eval_cases force row level security;
create policy eval_cases_tenant on eval_cases using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Runs of a suite against a model route.
create table eval_runs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    suite_id uuid not null,
    model_route_id uuid,
    status text not null default 'running' check (status in ('queued', 'running', 'passed', 'failed', 'error', 'cancelled')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    config jsonb not null default '{}',
    cases_total integer,
    cases_passed integer not null default 0,
    cases_failed integer not null default 0,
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
    for each row execute function kazsocial_touch_updated_at();
alter table eval_runs enable row level security;
alter table eval_runs force row level security;
create policy eval_runs_tenant on eval_runs using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The result of each case in a run.
create table eval_results (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    run_id uuid not null,
    case_id uuid not null,
    passed boolean not null,
    score numeric,
    output jsonb,
    scores jsonb not null default '{}',
    verdicts jsonb not null default '[]',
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
    for each row execute function kazsocial_touch_updated_at();
alter table eval_results enable row level security;
alter table eval_results force row level security;
create policy eval_results_tenant on eval_results using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
