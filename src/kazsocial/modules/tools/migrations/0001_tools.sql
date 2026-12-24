-- 0001_tools: moved from the legacy 0011_models_agent (docs/08-modules.md).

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
    for each row execute function kazsocial_touch_updated_at();
alter table mcp_servers enable row level security;
alter table mcp_servers force row level security;
create policy mcp_servers_tenant on mcp_servers using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
