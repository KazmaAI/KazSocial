-- 0005_objects: Objects: every stored file, its scan verdict, encryption and retention.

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
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, uploaded_by) references members (tenant_id, id) on delete set null (uploaded_by)
);
create index media_objects_tenant_idx on media_objects (tenant_id, created_at);
create index media_objects_scan_status_idx on media_objects (tenant_id, scan_status);
create index media_objects_sha256_idx on media_objects (tenant_id, sha256);
create trigger media_objects_touch before update on media_objects
    for each row execute function kazmax_touch_updated_at();
alter table media_objects enable row level security;
alter table media_objects force row level security;
create policy media_objects_tenant on media_objects using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
