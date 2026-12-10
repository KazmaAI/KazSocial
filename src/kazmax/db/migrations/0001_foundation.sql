-- 0001_foundation: extensions, shared functions and the global tables.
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

-- Organisations. The platform tenant (below) owns install-wide rows: platform alerts and health checks,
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

insert into tenants (id, slug, name_en, name_ar, kind)
values ('00000000-0000-7000-8000-000000000001', 'platform', 'Platform', 'المنصة', 'platform');

-- People who can sign in. A person joins organisations as members.
create table users (
    id uuid primary key,
    email text not null,
    email_folded text not null unique,
    display_name text,
    locale text not null default 'en' check (locale in ('en', 'ar')),
    status text not null default 'active' check (status in ('active', 'locked', 'disabled', 'deleted')),
    platform_operator boolean not null default false,
    email_verified_at timestamptz,
    last_sign_in_at timestamptz,
    locked_until timestamptz,
    deleted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create trigger users_touch before update on users for each row execute function kazmax_touch_updated_at();

-- How a user is known to each identity provider.
create table user_identities (
    id uuid primary key,
    user_id uuid not null references users (id) on delete cascade,
    provider text not null check (provider in ('local', 'oidc', 'saml', 'ldap', 'x', 'scim')),
    issuer text not null,
    subject text not null,
    email_at_provider text,
    last_used_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (provider, issuer, subject)
);
create index user_identities_user_idx on user_identities (user_id);
create trigger user_identities_touch before update on user_identities
    for each row execute function kazmax_touch_updated_at();

-- Credentials: one-way verifiers only (an argon2id hash, a WebAuthn public key, hashed recovery codes).
-- A reversible secret such as a TOTP seed is a vault reference under the platform tenant.
create table user_credentials (
    id uuid primary key,
    user_id uuid not null references users (id) on delete cascade,
    kind text not null check (kind in ('password', 'totp', 'webauthn', 'recovery_codes')),
    label text,
    verifier text,
    secret_ref_id uuid,
    webauthn_credential_id bytea,
    sign_count bigint,
    last_used_at timestamptz,
    disabled_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check (verifier is not null or secret_ref_id is not null)
);
create index user_credentials_user_idx on user_credentials (user_id, kind);
create trigger user_credentials_touch before update on user_credentials
    for each row execute function kazmax_touch_updated_at();

-- Sessions, by the hash of their token.
create table user_sessions (
    id uuid primary key,
    user_id uuid not null references users (id) on delete cascade,
    token_hash bytea not null unique,
    active_tenant uuid references tenants (id),
    ip inet,
    user_agent text,
    mfa_at timestamptz,
    expires_at timestamptz not null,
    idle_expires_at timestamptz,
    revoked_at timestamptz,
    last_seen_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create index user_sessions_user_idx on user_sessions (user_id, expires_at);
create trigger user_sessions_touch before update on user_sessions
    for each row execute function kazmax_touch_updated_at();

-- Applied migrations, written by the migration runner.
create table schema_migrations (
    id uuid primary key,
    version text not null unique,
    name text not null,
    checksum text not null,
    applied_at timestamptz not null default now(),
    execution_ms integer,
    applied_by text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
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
