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
