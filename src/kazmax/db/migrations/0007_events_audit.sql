-- 0007_events_audit: Events and audit: the outbox, webhooks, the append-only audit log and SIEM targets.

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
