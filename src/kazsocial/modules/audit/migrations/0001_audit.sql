-- 0001_audit: moved from the legacy 0007_events_audit (docs/08-modules.md).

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
    for each row execute function kazsocial_refuse_change();
create trigger audit_log_no_truncate before truncate on audit_log
    for each statement execute function kazsocial_refuse_change();
alter table audit_log enable row level security;
alter table audit_log force row level security;
create policy audit_log_tenant on audit_log using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
