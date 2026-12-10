-- 0001_foundation: the global user tables. Extensions, shared functions, tenants, applied
-- migrations and tenant routes moved to the storage module (docs/08-modules.md).

-insert into tenants (id, slug, name_en, name_ar, kind)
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
