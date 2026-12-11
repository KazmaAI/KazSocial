-- 0011_models_agent: Models and the agent: providers, routes, budgets, prompts, tool tiers, runs and steps.

-- Named prompts of the agent.
create table prompts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    key text not null,
    purpose text not null,
    description text,
    current_version integer,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index prompts_tenant_idx on prompts (tenant_id, created_at);
create unique index prompts_key_idx on prompts (tenant_id, key, coalesce(workspace_id, '00000000-0000-0000-0000-000000000000'::uuid));
create trigger prompts_touch before update on prompts
    for each row execute function kazmax_touch_updated_at();
alter table prompts enable row level security;
alter table prompts force row level security;
create policy prompts_tenant on prompts using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Every version of a prompt, with who approved it.
create table prompt_versions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    prompt_id uuid not null,
    version integer not null,
    language text not null default 'both' check (language in ('en', 'ar', 'both')),
    body text not null,
    variables text[] not null default '{}',
    author_id uuid,
    approved_by uuid,
    approved_at timestamptz,
    notes text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, prompt_id, version),
    unique (tenant_id, id),
    foreign key (tenant_id, prompt_id) references prompts (tenant_id, id) on delete cascade,
    foreign key (tenant_id, author_id) references members (tenant_id, id) on delete set null (author_id),
    foreign key (tenant_id, approved_by) references members (tenant_id, id) on delete set null (approved_by)
);
create index prompt_versions_tenant_idx on prompt_versions (tenant_id, created_at);
create trigger prompt_versions_touch before update on prompt_versions
    for each row execute function kazmax_touch_updated_at();
alter table prompt_versions enable row level security;
alter table prompt_versions force row level security;
create policy prompt_versions_tenant on prompt_versions using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- The tier of each tool.
create table tool_policies (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    tool text not null,
    tier text not null default 'gated' check (tier in ('safe', 'gated', 'danger', 'denied')),
    rate_limit_per_hour integer,
    applies_to_role_ids uuid[] not null default '{}',
    notes text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index tool_policies_tenant_idx on tool_policies (tenant_id, created_at);
create unique index tool_policies_tool_idx on tool_policies (tenant_id, tool, coalesce(workspace_id, '00000000-0000-0000-0000-000000000000'::uuid));
create trigger tool_policies_touch before update on tool_policies
    for each row execute function kazmax_touch_updated_at();
alter table tool_policies enable row level security;
alter table tool_policies force row level security;
create policy tool_policies_tenant on tool_policies using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- MCP servers the agent may use; credentials are vault references.
create table mcp_servers (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    name text not null,
    transport text not null check (transport in ('streamable_http', 'sse', 'stdio')),
    url text,
    command text[] not null default '{}',
    secret_ref_id uuid,
    allowed_tools text[] not null default '{}',
    default_tier text not null default 'gated' check (default_tier in ('safe', 'gated', 'danger')),
    enabled boolean not null default true,
    last_check_at timestamptz,
    last_check_ok boolean,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    check (transport = 'stdio' or url is not null),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, secret_ref_id) references secret_refs (tenant_id, id) on delete set null (secret_ref_id)
);
create index mcp_servers_tenant_idx on mcp_servers (tenant_id, created_at);
create trigger mcp_servers_touch before update on mcp_servers
    for each row execute function kazmax_touch_updated_at();
alter table mcp_servers enable row level security;
alter table mcp_servers force row level security;
create policy mcp_servers_tenant on mcp_servers using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- One run of the agent and what started it.
create table agent_runs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    x_account_id uuid,
    trigger text not null check (trigger in ('mention', 'dm', 'schedule', 'manual', 'monitor', 'chat', 'api', 'eval')),
    trigger_ref text,
    persona_id uuid,
    status text not null default 'running' check (status in ('running', 'succeeded', 'failed', 'refused', 'cancelled', 'timed_out')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    input_tokens integer not null default 0,
    output_tokens integer not null default 0,
    cost_micros bigint not null default 0,
    error_code text,
    trace_id text,
    initiated_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, x_account_id) references x_accounts (tenant_id, id) on delete set null (x_account_id),
    foreign key (tenant_id, persona_id) references personas (tenant_id, id) on delete set null (persona_id),
    foreign key (tenant_id, initiated_by) references members (tenant_id, id) on delete set null (initiated_by)
);
create index agent_runs_tenant_idx on agent_runs (tenant_id, created_at);
create index agent_runs_status_started_at_idx on agent_runs (tenant_id, status, started_at);
create trigger agent_runs_touch before update on agent_runs
    for each row execute function kazmax_touch_updated_at();
alter table agent_runs enable row level security;
alter table agent_runs force row level security;
create policy agent_runs_tenant on agent_runs using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- The steps of a run.
create table agent_steps (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    run_id uuid not null,
    seq integer not null,
    kind text not null check (kind in ('model_call', 'tool_call', 'retrieval', 'moderation', 'approval', 'decision', 'note')),
    name text,
    input_ref text,
    output_ref text,
    summary text,
    status text not null default 'ok' check (status in ('ok', 'error', 'refused')),
    started_at timestamptz,
    finished_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, run_id, seq),
    unique (tenant_id, id),
    foreign key (tenant_id, run_id) references agent_runs (tenant_id, id) on delete cascade
);
create index agent_steps_tenant_idx on agent_steps (tenant_id, created_at);
create trigger agent_steps_touch before update on agent_steps
    for each row execute function kazmax_touch_updated_at();
alter table agent_steps enable row level security;
alter table agent_steps force row level security;
create policy agent_steps_tenant on agent_steps using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Tool calls of a run; arguments masked by key and by value before writing.
create table tool_calls (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    run_id uuid not null,
    step_id uuid,
    tool text not null,
    arguments jsonb not null default '{}',
    tier text,
    approval_request_id uuid,
    effect_id uuid,
    outcome text check (outcome in ('done', 'refused', 'unknown', 'error', 'denied')),
    result_summary text,
    started_at timestamptz,
    finished_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, run_id) references agent_runs (tenant_id, id) on delete cascade,
    foreign key (tenant_id, step_id) references agent_steps (tenant_id, id) on delete set null (step_id),
    foreign key (tenant_id, effect_id) references effect_journal (tenant_id, id) on delete set null (effect_id)
);
create index tool_calls_tenant_idx on tool_calls (tenant_id, created_at);
create index tool_calls_run_id_idx on tool_calls (tenant_id, run_id);
create index tool_calls_tool_created_at_idx on tool_calls (tenant_id, tool, created_at);
create trigger tool_calls_touch before update on tool_calls
    for each row execute function kazmax_touch_updated_at();
alter table tool_calls enable row level security;
alter table tool_calls force row level security;
create policy tool_calls_tenant on tool_calls using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
