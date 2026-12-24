-- 0001_observability: moved from the legacy 0020_observability_metering (docs/08-modules.md).
-- References to members are not kept: those tables belong to higher modules,
-- and references only point down (docs/08-modules.md). The columns stay.

-- Alerts fired from the catalogue, de-duplicated by fingerprint while firing.
create table alert_firings (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    alert_id text not null,
    severity text not null check (severity in ('info', 'warning', 'critical')),
    fingerprint text not null default '',
    fired_at timestamptz not null default now(),
    last_seen_at timestamptz not null default now(),
    occurrences integer not null default 1,
    resolved_at timestamptz,
    acknowledged_by uuid,
    acknowledged_at timestamptz,
    notified_at timestamptz,
    details jsonb not null default '{}',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id)
);
create index alert_firings_tenant_idx on alert_firings (tenant_id, created_at);
create index alert_firings_alert_id_fired_at_idx on alert_firings (tenant_id, alert_id, fired_at);
create unique index alert_firings_open_idx on alert_firings (tenant_id, alert_id, fingerprint) where resolved_at is null;
create trigger alert_firings_touch before update on alert_firings
    for each row execute function kazsocial_touch_updated_at();
alter table alert_firings enable row level security;
alter table alert_firings force row level security;
create policy alert_firings_tenant on alert_firings using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Results of health checks over time.
create table health_checks (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    scope text not null default 'tenant' check (scope in ('platform', 'tenant', 'account', 'channel', 'provider')),
    scope_ref text,
    state text not null check (state in ('ok', 'degraded', 'failing')),
    latency_ms integer,
    detail text not null default '',
    checked_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id)
);
create index health_checks_tenant_idx on health_checks (tenant_id, created_at);
create index health_checks_name_checked_at_idx on health_checks (tenant_id, name, checked_at);
create trigger health_checks_touch before update on health_checks
    for each row execute function kazsocial_touch_updated_at();
alter table health_checks enable row level security;
alter table health_checks force row level security;
create policy health_checks_tenant on health_checks using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Moved from the legacy 0007_events_audit.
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
    for each row execute function kazsocial_touch_updated_at();
alter table siem_destinations enable row level security;
alter table siem_destinations force row level security;
create policy siem_destinations_tenant on siem_destinations using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
