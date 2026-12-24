-- 0001_events: moved from the legacy 0007_events_audit (docs/08-modules.md).
-- References to workspaces, members are not kept: those tables belong to higher modules,
-- and references only point down (docs/08-modules.md). The columns stay.

-- The outbox: one event per change of state, written in the same transaction.
create table domain_events (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    seq bigint generated always as identity,
    event_type text not null,
    workspace_id uuid,
    aggregate_type text not null,
    aggregate_id text not null,
    actor_kind text check (actor_kind in ('member', 'service_account', 'api_key', 'system')),
    actor_id uuid,
    payload jsonb not null default '{}',
    occurred_at timestamptz not null default now(),
    trace_id text,
    status text not null default 'pending' check (status in ('pending', 'dispatched', 'failed')),
    attempts integer not null default 0,
    next_attempt_at timestamptz,
    dispatched_at timestamptz,
    last_error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, seq),
    unique (tenant_id, id)
);
create index domain_events_tenant_idx on domain_events (tenant_id, created_at);
create index domain_events_event_type_occurred_at_idx on domain_events (tenant_id, event_type, occurred_at);
create index domain_events_aggregate_type_aggregate_id_idx on domain_events (tenant_id, aggregate_type, aggregate_id);
create index domain_events_pending_idx on domain_events (next_attempt_at, seq) where status <> 'dispatched';
create trigger domain_events_touch before update on domain_events
    for each row execute function kazsocial_touch_updated_at();
alter table domain_events enable row level security;
alter table domain_events force row level security;
create policy domain_events_tenant on domain_events using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Webhook endpoints; the signing secret is a vault reference.
create table webhook_endpoints (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    url text not null,
    description text not null default '',
    event_types text[] not null default '{}',
    signing_secret_ref_id uuid not null,
    algorithm text not null default 'hmac_sha256' check (algorithm in ('hmac_sha256', 'ed25519')),
    status text not null default 'active' check (status in ('active', 'failing', 'disabled')),
    consecutive_failures integer not null default 0,
    retry jsonb not null default '{}'::jsonb,
    last_success_at timestamptz,
    last_failure_at timestamptz,
    disabled_at timestamptz,
    disabled_reason text,
    client_certificate_ref_id uuid,
    created_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, signing_secret_ref_id) references secret_refs (tenant_id, id) on delete restrict,
    foreign key (tenant_id, client_certificate_ref_id) references secret_refs (tenant_id, id) on delete set null (client_certificate_ref_id)
);
create index webhook_endpoints_tenant_idx on webhook_endpoints (tenant_id, created_at);
create index webhook_endpoints_status_idx on webhook_endpoints (tenant_id, status);
create trigger webhook_endpoints_touch before update on webhook_endpoints
    for each row execute function kazsocial_touch_updated_at();
alter table webhook_endpoints enable row level security;
alter table webhook_endpoints force row level security;
create policy webhook_endpoints_tenant on webhook_endpoints using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Each delivery of an event to an endpoint.
create table webhook_deliveries (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    endpoint_id uuid not null,
    event_id uuid not null,
    attempt integer not null default 0,
    status text not null default 'pending' check (status in ('pending', 'delivered', 'retrying', 'failed', 'unknown')),
    http_status integer,
    elapsed_ms integer,
    next_attempt_at timestamptz,
    effect_id uuid,
    delivered_at timestamptz,
    error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, endpoint_id) references webhook_endpoints (tenant_id, id) on delete cascade,
    foreign key (tenant_id, event_id) references domain_events (tenant_id, id) on delete cascade,
    foreign key (tenant_id, effect_id) references effect_journal (tenant_id, id) on delete set null (effect_id)
);
create index webhook_deliveries_tenant_idx on webhook_deliveries (tenant_id, created_at);
create index webhook_deliveries_endpoint_id_created_at_idx on webhook_deliveries (tenant_id, endpoint_id, created_at);
create index webhook_deliveries_event_id_idx on webhook_deliveries (tenant_id, event_id);
create index webhook_deliveries_due_idx on webhook_deliveries (next_attempt_at) where status in ('pending', 'retrying');
create trigger webhook_deliveries_touch before update on webhook_deliveries
    for each row execute function kazsocial_touch_updated_at();
alter table webhook_deliveries enable row level security;
alter table webhook_deliveries force row level security;
create policy webhook_deliveries_tenant on webhook_deliveries using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
