-- 0001_security: Security: key versions, secret references, the built-in vault and security events.

-- Key versions. Never key material in clear: a provider keeps the key, or it is stored wrapped.
create table encryption_keys (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    purpose text not null check (purpose in ('vault', 'column', 'blind_index', 'audit_seal', 'pseudonym', 'webhook_signing', 'backup')),
    provider text not null check (provider in ('local', 'aws_kms', 'azure_key_vault', 'gcp_kms', 'vault_transit', 'pkcs11')),
    external_key_id text,
    version integer not null,
    status text not null default 'active' check (status in ('active', 'retiring', 'retired', 'destroyed')),
    wrapped_key bytea,
    activated_at timestamptz,
    retire_after timestamptz,
    retired_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, purpose, version),
    unique (tenant_id, id)
);
create index encryption_keys_tenant_idx on encryption_keys (tenant_id, created_at);
create unique index encryption_keys_one_active_idx on encryption_keys (tenant_id, purpose) where status = 'active';
create trigger encryption_keys_touch before update on encryption_keys
    for each row execute function kazsocial_touch_updated_at();
alter table encryption_keys enable row level security;
alter table encryption_keys force row level security;
create policy encryption_keys_tenant on encryption_keys using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- References to secrets. The value lives in the vault (vault_secrets or an outside vault).
create table secret_refs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    purpose text not null,
    provider text not null default 'builtin' check (provider in ('builtin', 'hashicorp_vault', 'aws_secrets_manager', 'azure_key_vault', 'gcp_secret_manager', 'kubernetes', 'mounted_files', 'environment')),
    external_ref text,
    current_version integer not null default 1,
    rotation_days integer,
    rotated_at timestamptz,
    expires_at timestamptz,
    owner_area text,
    deleted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id)
);
create index secret_refs_tenant_idx on secret_refs (tenant_id, created_at);
create trigger secret_refs_touch before update on secret_refs
    for each row execute function kazsocial_touch_updated_at();
alter table secret_refs enable row level security;
alter table secret_refs force row level security;
create policy secret_refs_tenant on secret_refs using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The built-in vault: each secret version sealed with AES-256-GCM under a wrapped data key.
create table vault_secrets (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    secret_ref_id uuid not null,
    version integer not null,
    algorithm text not null default 'AES-256-GCM',
    nonce bytea not null,
    ciphertext bytea not null,
    wrapped_data_key bytea not null,
    encryption_key_id uuid not null,
    destroyed_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, secret_ref_id, version),
    unique (tenant_id, id),
    foreign key (tenant_id, secret_ref_id) references secret_refs (tenant_id, id) on delete cascade,
    foreign key (tenant_id, encryption_key_id) references encryption_keys (tenant_id, id) on delete restrict
);
create index vault_secrets_tenant_idx on vault_secrets (tenant_id, created_at);
create trigger vault_secrets_touch before update on vault_secrets
    for each row execute function kazsocial_touch_updated_at();
alter table vault_secrets enable row level security;
alter table vault_secrets force row level security;
create policy vault_secrets_tenant on vault_secrets using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Security events: failed sign-ins, refusals, blocked addresses, found secrets. Masked before writing.
create table security_events (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    kind text not null check (kind in ('sign_in_failed', 'sign_in_locked', 'mfa_failed', 'rate_limited', 'csrf_rejected', 'ip_refused', 'certificate_refused', 'ssrf_blocked', 'signature_invalid', 'secret_detected', 'malware_found', 'permission_denied', 'tenant_mismatch', 'key_rotated', 'secret_rotated', 'prompt_injection_suspected')),
    severity text not null default 'warning' check (severity in ('info', 'warning', 'critical')),
    occurred_at timestamptz not null default now(),
    ip inet,
    user_agent text,
    subject_hint text,
    actor_kind text check (actor_kind in ('member', 'service_account', 'api_key', 'system')),
    actor_id uuid,
    details jsonb not null default '{}',
    forwarded_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id)
);
create index security_events_tenant_idx on security_events (tenant_id, created_at);
create index security_events_kind_occurred_at_idx on security_events (tenant_id, kind, occurred_at);
create index security_events_occurred_at_idx on security_events (tenant_id, occurred_at);
create trigger security_events_touch before update on security_events
    for each row execute function kazsocial_touch_updated_at();
alter table security_events enable row level security;
alter table security_events force row level security;
create policy security_events_tenant on security_events using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
