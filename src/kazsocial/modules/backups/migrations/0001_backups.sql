-- 0001_backups: backups, restores and restore drills, so backups prove themselves.
-- initiated_by names a member without a reference: tenancy sits above backups (docs/08-modules.md).

-- Backups, restores and restore drills, so backups prove themselves (install-wide runs live under the
-- platform tenant).
create table backup_runs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    kind text not null check (kind in ('postgres_dump', 'objects', 'restic_snapshot', 'restore', 'restore_drill', 'tenant_export')),
    status text not null default 'running' check (status in ('running', 'succeeded', 'failed')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    size_bytes bigint,
    target text,
    snapshot_ref text,
    checksum text,
    checks jsonb not null default '{}',
    error_code text,
    initiated_by_kind text not null default 'schedule' check (initiated_by_kind in ('schedule', 'member', 'system')),
    initiated_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id)
);
create index backup_runs_tenant_idx on backup_runs (tenant_id, created_at);
create index backup_runs_kind_started_at_idx on backup_runs (tenant_id, kind, started_at);
create trigger backup_runs_touch before update on backup_runs
    for each row execute function kazsocial_touch_updated_at();
alter table backup_runs enable row level security;
alter table backup_runs force row level security;
create policy backup_runs_tenant on backup_runs using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
