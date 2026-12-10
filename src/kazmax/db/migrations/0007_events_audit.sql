-- 0007_events_audit: Events and audit: the outbox, webhooks, the append-only audit log and SIEM targets.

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
