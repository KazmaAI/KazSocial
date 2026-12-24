-- 0001_models: moved from the legacy 0011_models_agent (docs/08-modules.md).
-- References to agent_runs are not kept: those tables belong to higher modules,
-- and references only point down (docs/08-modules.md). The columns stay.

-- Model endpoints per tenant (any OpenAI-compatible one, local or hosted).
create table model_providers (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    option_id text not null,
    kind text not null default 'hosted' check (kind in ('hosted', 'self_hosted', 'in_process')),
    base_url text,
    api_key_ref_id uuid,
    headers_ref_id uuid,
    region text,
    residency text not null default 'any' check (residency in ('any', 'region', 'in_country', 'on_premises')),
    retry jsonb not null default '{}',
    requests_per_minute integer,
    extra jsonb not null default '{}',
    enabled boolean not null default true,
    last_check_at timestamptz,
    last_check_ok boolean,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, api_key_ref_id) references secret_refs (tenant_id, id) on delete set null (api_key_ref_id),
    foreign key (tenant_id, headers_ref_id) references secret_refs (tenant_id, id) on delete set null (headers_ref_id)
);
create index model_providers_tenant_idx on model_providers (tenant_id, created_at);
create trigger model_providers_touch before update on model_providers
    for each row execute function kazsocial_touch_updated_at();
alter table model_providers enable row level security;
alter table model_providers force row level security;
create policy model_providers_tenant on model_providers using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Which model does which job, with fallbacks.
create table model_routes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    role text not null,
    provider_id uuid not null,
    model text not null,
    fallback_route_ids uuid[] not null default '{}',
    priority integer not null default 0,
    max_tokens integer,
    temperature numeric(3, 2),
    reasoning text,
    timeout_s integer,
    enabled boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, provider_id) references model_providers (tenant_id, id) on delete restrict
);
create index model_routes_tenant_idx on model_routes (tenant_id, created_at);
create index model_routes_role_priority_idx on model_routes (tenant_id, role, priority);
create trigger model_routes_touch before update on model_routes
    for each row execute function kazsocial_touch_updated_at();
alter table model_routes enable row level security;
alter table model_routes force row level security;
create policy model_routes_tenant on model_routes using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Every model call: tokens, cost and outcome.
create table model_usage (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    provider_id uuid,
    route_id uuid,
    agent_run_id uuid,
    model text not null,
    role text check (role in ('drafting', 'replying', 'classification', 'embeddings', 'reranking', 'moderation', 'translation', 'vision', 'speech_to_text', 'text_to_speech', 'image_generation', 'summarisation', 'extraction', 'reviewing', 'judging', 'agent', 'ocr')),
    fallback_from jsonb,
    input_tokens integer not null default 0,
    output_tokens integer not null default 0,
    cached_tokens integer not null default 0,
    reasoning_tokens integer not null default 0,
    cost_micros bigint,
    currency text not null default 'USD',
    latency_ms integer,
    outcome text not null default 'ok' check (outcome in ('ok', 'error', 'refused', 'timeout', 'fallback')),
    occurred_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, provider_id) references model_providers (tenant_id, id) on delete set null (provider_id),
    foreign key (tenant_id, route_id) references model_routes (tenant_id, id) on delete set null (route_id)
);
create index model_usage_tenant_idx on model_usage (tenant_id, created_at);
create index model_usage_occurred_at_idx on model_usage (tenant_id, occurred_at);
create index model_usage_model_occurred_at_idx on model_usage (tenant_id, model, occurred_at);
create trigger model_usage_touch before update on model_usage
    for each row execute function kazsocial_touch_updated_at();
alter table model_usage enable row level security;
alter table model_usage force row level security;
create policy model_usage_tenant on model_usage using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Spending limits on models.
create table model_budgets (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    scope text not null default 'tenant' check (scope in ('tenant', 'workspace', 'role', 'connected_account')),
    scope_ref text,
    period text not null default 'month' check (period in ('day', 'week', 'month')),
    limit_micros bigint not null check (limit_micros >= 0),
    warn_at_percent smallint not null default 80 check (warn_at_percent between 0 and 100),
    currency text not null default 'USD',
    on_exhaust text not null default 'stop' check (on_exhaust in ('warn', 'fallback_cheaper', 'stop')),
    role text check (role in ('drafting', 'replying', 'classification', 'embeddings', 'reranking', 'moderation', 'translation', 'vision', 'speech_to_text', 'text_to_speech', 'image_generation', 'summarisation', 'extraction', 'reviewing', 'judging', 'agent', 'ocr')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index model_budgets_tenant_idx on model_budgets (tenant_id, created_at);
create trigger model_budgets_touch before update on model_budgets
    for each row execute function kazsocial_touch_updated_at();
alter table model_budgets enable row level security;
alter table model_budgets force row level security;
create policy model_budgets_tenant on model_budgets using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Spend held against budgets before a paid call, settled with what it cost.
create table model_spend_reservations (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    role text,
    agent_run_id uuid,
    micros bigint not null check (micros >= 0),
    budget_ids uuid[] not null default '{}',
    status text not null default 'held' check (status in ('held', 'settled', 'released', 'expired')),
    settled_micros bigint,
    expires_at timestamptz not null,
    settled_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index model_spend_reservations_tenant_idx on model_spend_reservations (tenant_id, created_at);
create index model_spend_reservations_status_expires_at_idx on model_spend_reservations (tenant_id, status, expires_at);
create trigger model_spend_reservations_touch before update on model_spend_reservations
    for each row execute function kazsocial_touch_updated_at();
alter table model_spend_reservations enable row level security;
alter table model_spend_reservations force row level security;
create policy model_spend_reservations_tenant on model_spend_reservations using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
