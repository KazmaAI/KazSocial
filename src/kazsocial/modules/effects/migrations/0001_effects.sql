-- 0001_effects: moved from the legacy 0006_effects_jobs (docs/08-modules.md).
-- References to workspaces are not kept: those tables belong to higher modules,
-- and references only point down (docs/08-modules.md). The columns stay.

-- Every outward action, recorded before it runs and after it returns. Unknown outcomes are never retried
-- blindly.
create table effect_journal (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    kind text not null,
    target text not null,
    idempotency_key text not null,
    request_digest text not null,
    status text not null default 'pending' check (status in ('pending', 'running', 'done', 'refused', 'unknown', 'reconciled_done', 'reconciled_absent', 'abandoned')),
    attempt integer not null default 1,
    summary text not null default '',
    external_id text,
    detail text not null default '',
    actor_kind text check (actor_kind in ('member', 'service_account', 'api_key', 'system')),
    actor_id uuid,
    job_id uuid,
    deferred boolean not null default false,
    started_at timestamptz,
    finished_at timestamptz,
    reconciled_at timestamptz,
    reconciled_by text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, idempotency_key),
    unique (tenant_id, id)
);
create index effect_journal_tenant_idx on effect_journal (tenant_id, created_at);
create index effect_journal_status_created_at_idx on effect_journal (tenant_id, status, created_at);
create index effect_journal_kind_created_at_idx on effect_journal (tenant_id, kind, created_at);
create trigger effect_journal_touch before update on effect_journal
    for each row execute function kazsocial_touch_updated_at();
alter table effect_journal enable row level security;
alter table effect_journal force row level security;
create policy effect_journal_tenant on effect_journal using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Idempotency keys of API requests, with the response to replay.
create table idempotency_keys (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    scope text not null,
    key text not null,
    request_digest text not null,
    state text not null default 'in_progress' check (state in ('in_progress', 'completed')),
    response_status integer,
    response_body bytea,
    response_content_type text,
    locked_until timestamptz,
    expires_at timestamptz not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, scope, key),
    unique (tenant_id, id)
);
create index idempotency_keys_tenant_idx on idempotency_keys (tenant_id, created_at);
create index idempotency_keys_expires_at_idx on idempotency_keys (tenant_id, expires_at);
create trigger idempotency_keys_touch before update on idempotency_keys
    for each row execute function kazsocial_touch_updated_at();
alter table idempotency_keys enable row level security;
alter table idempotency_keys force row level security;
create policy idempotency_keys_tenant on idempotency_keys using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
