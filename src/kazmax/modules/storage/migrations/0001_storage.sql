-- 0001_storage: extensions, shared functions, the organisations, applied migrations and tenant routes.
--
-- Global tables carry no tenant_id, except tenant_routes, which maps an outside key to its organisation
-- for work that arrives before any organisation is known. Every other table carries tenant_id, has row
-- security enabled and forced, and one policy that limits every row to current_setting('kazmax.tenant_id').
-- The setting is bound per transaction (set_config(..., true)); with no tenant bound, current_setting
-- raises or the cast fails, so work with no tenant reads nothing and writes nothing.
--
-- Identifiers are UUID v7, supplied by the application (kazmax.kernel.ids.new_id). Secrets are never stored
-- in a table: a column holds a reference into the vault (secret_refs).

create extension if not exists vector;

create function kazmax_touch_updated_at() returns trigger
language plpgsql as $$
begin
    new.updated_at := now();
    return new;
end;
$$;

create function kazmax_refuse_change() returns trigger
language plpgsql as $$
begin
    raise exception 'kazmax: % is append-only; % refused', tg_table_name, tg_op
        using errcode = 'insufficient_privilege';
end;
$$;

- Organisations. The platform tenant (below) owns install-wide rows: platform alerts and health checks,
-- install-level secrets (such as the TOTP seeds of global users), backup records and the plan catalogue.
create table tenants (
    id uuid primary key,
    slug text not null unique check (slug ~ '^[a-z0-9][a-z0-9-]{1,62}$'),
    name_en text not null,
    name_ar text not null,
    kind text not null default 'company'
        check (kind in ('platform', 'company', 'government', 'individual', 'nonprofit')),
    status text not null default 'active' check (status in ('active', 'suspended', 'offboarding', 'deleted')),
    data_region text not null default 'local',
    law_profile text,
    default_locale text not null default 'en' check (default_locale in ('en', 'ar')),
    timezone text not null default 'UTC',
    suspended_at timestamptz,
    deleted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create trigger tenants_touch before update on tenants for each row execute function kazmax_touch_updated_at();

-- Applied migrations, written by the migration runner. A version is unique within its source:
-- a module's id, or 'legacy' for kazmax/db/migrations while the code moves into modules.
create table schema_migrations (
    id uuid primary key,
    source text not null default 'legacy',
    version text not null,
    name text not null,
    checksum text not null,
    applied_at timestamptz not null default now(),
    execution_ms integer,
    applied_by text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (source, version)
);

-- Routes from an outside key to its organisation, for work that arrives before any organisation is
-- known: an X user id (account-activity webhooks), a chat app's bot or app id, a webhook endpoint id,
-- an API key's prefix. Each row is (kind, key, tenant_id) and holds nothing else. No row security: it
-- is read only to find the tenant, and the work then runs bound to that tenant.
create table tenant_routes (
    id uuid primary key,
    kind text not null check (kind in ('x_user_id', 'x_auth_state', 'chat_app', 'channel_webhook', 'webhook_endpoint', 'api_key_prefix', 'scim_token_prefix', 'oauth_client', 'sso_connection', 'email_domain', 'billing_customer', 'invitation')),
    key text not null,
    tenant_id uuid not null references tenants (id),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (kind, key)
);
create index tenant_routes_tenant_idx on tenant_routes (tenant_id);
create trigger tenant_routes_touch before update on tenant_routes
    for each row execute function kazmax_touch_updated_at();

-- Files in the object store, and backups. Their workspace_id, uploaded_by and initiated_by
-- name a tenancy row without a reference: tenancy sits above storage (docs/08-modules.md).

-- Files in the object store. A file is unusable until its scan says clean.
create table media_objects (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    store text not null,
    bucket text,
    object_key text not null,
    content_type text not null,
    size_bytes bigint not null check (size_bytes >= 0),
    sha256 text,
    scan_status text not null default 'pending' check (scan_status in ('pending', 'clean', 'infected', 'error', 'skipped')),
    scan_engine text,
    scan_signature text,
    scanned_at timestamptz,
    encryption text not null default 'provider_managed' check (encryption in ('none', 'provider_managed', 'kms', 'customer_key')),
    retain_until timestamptz,
    legal_hold boolean not null default false,
    origin text not null default 'upload' check (origin in ('upload', 'x_media', 'export', 'kb_document', 'backup', 'report', 'generated')),
    uploaded_by uuid,
    region text,
    deleted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, object_key),
    unique (tenant_id, id)
);
create index media_objects_tenant_idx on media_objects (tenant_id, created_at);
create index media_objects_scan_status_idx on media_objects (tenant_id, scan_status);
create index media_objects_sha256_idx on media_objects (tenant_id, sha256);
create trigger media_objects_touch before update on media_objects
    for each row execute function kazmax_touch_updated_at();
alter table media_objects enable row level security;
alter table media_objects force row level security;
create policy media_objects_tenant on media_objects using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table backup_runs enable row level security;
alter table backup_runs force row level security;
create policy backup_runs_tenant on backup_runs using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
