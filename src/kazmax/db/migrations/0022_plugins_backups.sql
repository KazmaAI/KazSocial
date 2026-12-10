-- 0022_plugins_backups: Plugins and backups: plugin installations, and backup and restore-drill records.

-- Plugins each tenant installed and enabled.
create table plugin_installations (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    version text not null,
    status text not null default 'installed' check (status in ('installed', 'enabled', 'disabled', 'incompatible', 'removed')),
    option_ids text[] not null default '{}',
    manifest jsonb not null,
    manifest_sha256 text not null,
    kazmax_requires text,
    installed_by uuid,
    installed_at timestamptz not null default now(),
    enabled_at timestamptz,
    removed_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, installed_by) references members (tenant_id, id) on delete set null (installed_by)
);
create index plugin_installations_tenant_idx on plugin_installations (tenant_id, created_at);
create trigger plugin_installations_touch before update on plugin_installations
    for each row execute function kazmax_touch_updated_at();
alter table plugin_installations enable row level security;
alter table plugin_installations force row level security;
create policy plugin_installations_tenant on plugin_installations using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    unique (tenant_id, id),
    foreign key (tenant_id, initiated_by) references members (tenant_id, id) on delete set null (initiated_by)
);
create index backup_runs_tenant_idx on backup_runs (tenant_id, created_at);
create index backup_runs_kind_started_at_idx on backup_runs (tenant_id, kind, started_at);
create trigger backup_runs_touch before update on backup_runs
    for each row execute function kazmax_touch_updated_at();
alter table backup_runs enable row level security;
alter table backup_runs force row level security;
create policy backup_runs_tenant on backup_runs using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
