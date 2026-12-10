-- 0007_events_audit: Events and audit: the outbox, webhooks, the append-only audit log and SIEM targets.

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
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index domain_events_tenant_idx on domain_events (tenant_id, created_at);
create index domain_events_event_type_occurred_at_idx on domain_events (tenant_id, event_type, occurred_at);
create index domain_events_aggregate_type_aggregate_id_idx on domain_events (tenant_id, aggregate_type, aggregate_id);
create index domain_events_pending_idx on domain_events (next_attempt_at, seq) where status <> 'dispatched';
create trigger domain_events_touch before update on domain_events
    for each row execute function kazmax_touch_updated_at();
alter table domain_events enable row level security;
alter table domain_events force row level security;
create policy domain_events_tenant on domain_events using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    max_attempts integer not null default 8,
    last_success_at timestamptz,
    last_failure_at timestamptz,
    disabled_at timestamptz,
    disabled_reason text,
    client_certificate_ref_id uuid,
    created_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, signing_secret_ref_id) references secret_refs (tenant_id, id) on delete restrict,
    foreign key (tenant_id, client_certificate_ref_id) references secret_refs (tenant_id, id) on delete set null (client_certificate_ref_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index webhook_endpoints_tenant_idx on webhook_endpoints (tenant_id, created_at);
create index webhook_endpoints_status_idx on webhook_endpoints (tenant_id, status);
create trigger webhook_endpoints_touch before update on webhook_endpoints
    for each row execute function kazmax_touch_updated_at();
alter table webhook_endpoints enable row level security;
alter table webhook_endpoints force row level security;
create policy webhook_endpoints_tenant on webhook_endpoints using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table webhook_deliveries enable row level security;
alter table webhook_deliveries force row level security;
create policy webhook_deliveries_tenant on webhook_deliveries using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- The append-only, hash-chained audit log. One chain per tenant: row_hash covers the entry and prev_hash.
-- Update, delete and truncate are refused.
create table audit_log (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    seq bigint not null,
    occurred_at timestamptz not null,
    actor_kind text not null check (actor_kind in ('member', 'service_account', 'api_key', 'system')),
    actor_id uuid,
    workspace_id uuid,
    action text not null,
    target_type text not null,
    target_id text,
    ip inet,
    user_agent text,
    trace_id text,
    via text,
    details jsonb not null default '{}',
    prev_hash bytea not null,
    row_hash bytea not null,
    hash_alg text not null default 'sha256',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, seq),
    unique (tenant_id, id)
);
create index audit_log_tenant_idx on audit_log (tenant_id, created_at);
create index audit_log_action_occurred_at_idx on audit_log (tenant_id, action, occurred_at);
create index audit_log_actor_id_occurred_at_idx on audit_log (tenant_id, actor_id, occurred_at);
create index audit_log_target_type_target_id_idx on audit_log (tenant_id, target_type, target_id);
create trigger audit_log_append_only before update or delete on audit_log
    for each row execute function kazmax_refuse_change();
create trigger audit_log_no_truncate before truncate on audit_log
    for each statement execute function kazmax_refuse_change();
alter table audit_log enable row level security;
alter table audit_log force row level security;
create policy audit_log_tenant on audit_log using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Where each organisation forwards its audit records and security events, with the cursor.
create table siem_destinations (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    kind text not null check (kind in ('splunk', 'elastic', 'sentinel', 'syslog', 'qradar', 'chronicle')),
    name text not null,
    endpoint text not null,
    credential_ref_id uuid,
    client_certificate_ref_id uuid,
    format text not null default 'json' check (format in ('json', 'ecs', 'cef', 'leef', 'udm', 'rfc5424')),
    include_security_events boolean not null default true,
    enabled boolean not null default true,
    last_forwarded_seq bigint not null default 0,
    last_success_at timestamptz,
    last_failure_at timestamptz,
    consecutive_failures integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, credential_ref_id) references secret_refs (tenant_id, id) on delete set null (credential_ref_id),
    foreign key (tenant_id, client_certificate_ref_id) references secret_refs (tenant_id, id) on delete set null (client_certificate_ref_id)
);
create index siem_destinations_tenant_idx on siem_destinations (tenant_id, created_at);
create trigger siem_destinations_touch before update on siem_destinations
    for each row execute function kazmax_touch_updated_at();
alter table siem_destinations enable row level security;
alter table siem_destinations force row level security;
create policy siem_destinations_tenant on siem_destinations using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
