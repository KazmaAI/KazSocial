-- 0004_identity: Identity: single sign-on, SCIM, API keys, service accounts, IP allowlists, MFA, OAuth.

-- Non-human actors that call the API.
create table service_accounts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    description text,
    workspace_id uuid,
    status text not null default 'active' check (status in ('active', 'disabled')),
    created_by uuid,
    last_used_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index service_accounts_tenant_idx on service_accounts (tenant_id, created_at);
create trigger service_accounts_touch before update on service_accounts
    for each row execute function kazmax_touch_updated_at();
alter table service_accounts enable row level security;
alter table service_accounts force row level security;
create policy service_accounts_tenant on service_accounts using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Outside issuers whose tokens a service account trusts (workload sign-in, no long-lived key).
create table workload_identities (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    service_account_id uuid not null,
    issuer text not null,
    subject_pattern text not null,
    audience text not null,
    enabled boolean not null default true,
    created_by uuid,
    last_used_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, service_account_id, issuer, subject_pattern, audience),
    unique (tenant_id, id),
    foreign key (tenant_id, service_account_id) references service_accounts (tenant_id, id) on delete cascade,
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index workload_identities_tenant_idx on workload_identities (tenant_id, created_at);
create index workload_identities_issuer_idx on workload_identities (tenant_id, issuer);
create trigger workload_identities_touch before update on workload_identities
    for each row execute function kazmax_touch_updated_at();
alter table workload_identities enable row level security;
alter table workload_identities force row level security;
create policy workload_identities_tenant on workload_identities using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- OIDC, SAML and LDAP connections per tenant.
create table sso_connections (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    kind text not null check (kind in ('oidc', 'saml', 'ldap')),
    name text not null,
    issuer text,
    metadata_url text,
    client_id text,
    client_secret_ref_id uuid,
    idp_certificate text,
    sp_key_ref_id uuid,
    ldap_url text,
    ldap_bind_dn text,
    ldap_bind_password_ref_id uuid,
    attribute_map jsonb not null default '{}',
    domains text[] not null default '{}',
    jit_provisioning boolean not null default true,
    default_role_id uuid,
    enabled boolean not null default false,
    enforced boolean not null default false,
    last_success_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, client_secret_ref_id) references secret_refs (tenant_id, id) on delete set null (client_secret_ref_id),
    foreign key (tenant_id, sp_key_ref_id) references secret_refs (tenant_id, id) on delete set null (sp_key_ref_id),
    foreign key (tenant_id, ldap_bind_password_ref_id) references secret_refs (tenant_id, id) on delete set null (ldap_bind_password_ref_id),
    foreign key (tenant_id, default_role_id) references roles (tenant_id, id) on delete set null (default_role_id)
);
create index sso_connections_tenant_idx on sso_connections (tenant_id, created_at);
create trigger sso_connections_touch before update on sso_connections
    for each row execute function kazmax_touch_updated_at();
alter table sso_connections enable row level security;
alter table sso_connections force row level security;
create policy sso_connections_tenant on sso_connections using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- SCIM provisioning tokens, stored as hashes.
create table scim_tokens (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    token_hash bytea not null,
    token_prefix text not null,
    sso_connection_id uuid,
    created_by uuid,
    expires_at timestamptz,
    last_used_at timestamptz,
    revoked_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, token_hash),
    unique (tenant_id, id),
    foreign key (tenant_id, sso_connection_id) references sso_connections (tenant_id, id) on delete set null (sso_connection_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index scim_tokens_tenant_idx on scim_tokens (tenant_id, created_at);
create trigger scim_tokens_touch before update on scim_tokens
    for each row execute function kazmax_touch_updated_at();
alter table scim_tokens enable row level security;
alter table scim_tokens force row level security;
create policy scim_tokens_tenant on scim_tokens using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- API keys, stored as hashes. A key carries its tenant id before its secret part.
create table api_keys (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    key_prefix text not null,
    key_hash bytea not null,
    scopes text[] not null default '{}',
    workspace_id uuid,
    service_account_id uuid,
    member_id uuid,
    created_by uuid,
    expires_at timestamptz,
    last_used_at timestamptz,
    last_used_ip inet,
    revoked_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, key_hash),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, service_account_id) references service_accounts (tenant_id, id) on delete set null (service_account_id),
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete set null (member_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index api_keys_tenant_idx on api_keys (tenant_id, created_at);
create index api_keys_key_prefix_idx on api_keys (tenant_id, key_prefix);
create trigger api_keys_touch before update on api_keys
    for each row execute function kazmax_touch_updated_at();
alter table api_keys enable row level security;
alter table api_keys force row level security;
create policy api_keys_tenant on api_keys using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Periodic reviews that every grant at a scope is still needed.
create table access_reviews (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    scope_kind text not null default 'tenant' check (scope_kind in ('tenant', 'org_unit', 'workspace', 'x_account')),
    scope_id uuid,
    started_by uuid,
    due_at timestamptz not null,
    status text not null default 'open' check (status in ('open', 'closed')),
    closed_at timestamptz,
    closed_by uuid,
    kept_count integer not null default 0,
    revoked_count integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check ((scope_kind = 'tenant') = (scope_id is null)),
    unique (tenant_id, id),
    foreign key (tenant_id, started_by) references members (tenant_id, id) on delete set null (started_by),
    foreign key (tenant_id, closed_by) references members (tenant_id, id) on delete set null (closed_by)
);
create index access_reviews_tenant_idx on access_reviews (tenant_id, created_at);
create index access_reviews_status_due_at_idx on access_reviews (tenant_id, status, due_at);
create trigger access_reviews_touch before update on access_reviews
    for each row execute function kazmax_touch_updated_at();
alter table access_reviews enable row level security;
alter table access_reviews force row level security;
create policy access_reviews_tenant on access_reviews using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Each grant a review covers, as it was when the review opened, and the decision on it.
create table access_review_items (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    review_id uuid not null,
    grant_id uuid,
    principal_kind text not null check (principal_kind in ('member', 'service_account', 'api_key', 'directory_group')),
    member_id uuid,
    principal_id uuid,
    directory_group text,
    role_id uuid,
    scope_kind text not null check (scope_kind in ('tenant', 'org_unit', 'workspace', 'x_account')),
    scope_id uuid,
    decision text not null default 'pending' check (decision in ('pending', 'keep', 'revoke')),
    decided_by uuid,
    decided_at timestamptz,
    note text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, review_id, grant_id),
    unique (tenant_id, id),
    foreign key (tenant_id, review_id) references access_reviews (tenant_id, id) on delete cascade,
    foreign key (tenant_id, grant_id) references member_roles (tenant_id, id) on delete set null (grant_id),
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete set null (member_id),
    foreign key (tenant_id, role_id) references roles (tenant_id, id) on delete set null (role_id),
    foreign key (tenant_id, decided_by) references members (tenant_id, id) on delete set null (decided_by)
);
create index access_review_items_tenant_idx on access_review_items (tenant_id, created_at);
create index access_review_items_review_id_decision_idx on access_review_items (tenant_id, review_id, decision);
create trigger access_review_items_touch before update on access_review_items
    for each row execute function kazmax_touch_updated_at();
alter table access_review_items enable row level security;
alter table access_review_items force row level security;
create policy access_review_items_tenant on access_review_items using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Just-in-time access: a role for a few minutes, approved by someone other than who asked.
create table role_elevations (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    principal_kind text not null default 'member' check (principal_kind in ('member', 'service_account', 'api_key', 'directory_group')),
    member_id uuid,
    principal_id uuid,
    directory_group text,
    role_id uuid not null,
    scope_kind text not null default 'tenant' check (scope_kind in ('tenant', 'org_unit', 'workspace', 'x_account')),
    scope_id uuid,
    minutes integer not null check (minutes between 1 and 1440),
    reason text not null,
    status text not null default 'pending' check (status in ('pending', 'active', 'denied', 'expired')),
    requested_by uuid,
    decided_by uuid,
    decided_at timestamptz,
    starts_at timestamptz,
    ends_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check ((principal_kind = 'member' and member_id is not null) or (principal_kind in ('service_account', 'api_key') and principal_id is not null) or (principal_kind = 'directory_group' and directory_group is not null)),
    check ((scope_kind = 'tenant') = (scope_id is null)),
    check (decided_by is null or decided_by is distinct from requested_by),
    check (ends_at is null or starts_at is null or ends_at > starts_at),
    unique (tenant_id, id),
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete cascade,
    foreign key (tenant_id, role_id) references roles (tenant_id, id) on delete restrict,
    foreign key (tenant_id, requested_by) references members (tenant_id, id) on delete set null (requested_by),
    foreign key (tenant_id, decided_by) references members (tenant_id, id) on delete set null (decided_by)
);
create index role_elevations_tenant_idx on role_elevations (tenant_id, created_at);
create index role_elevations_status_ends_at_idx on role_elevations (tenant_id, status, ends_at);
create index role_elevations_member_id_status_idx on role_elevations (tenant_id, member_id, status);
create trigger role_elevations_touch before update on role_elevations
    for each row execute function kazmax_touch_updated_at();
alter table role_elevations enable row level security;
alter table role_elevations force row level security;
create policy role_elevations_tenant on role_elevations using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Permissions no single principal may hold together (separation of duties).
create table separation_rules (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    permissions text[] not null check (cardinality(permissions) >= 2),
    description text,
    active boolean not null default true,
    created_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index separation_rules_tenant_idx on separation_rules (tenant_id, created_at);
create trigger separation_rules_touch before update on separation_rules
    for each row execute function kazmax_touch_updated_at();
alter table separation_rules enable row level security;
alter table separation_rules force row level security;
create policy separation_rules_tenant on separation_rules using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Address ranges allowed per surface; enforced in one place (the request guard).
create table ip_allowlists (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    scope text not null default 'tenant' check (scope in ('tenant', 'workspace', 'api_key', 'service_account')),
    workspace_id uuid,
    api_key_id uuid,
    service_account_id uuid,
    cidr cidr not null,
    surface text not null default 'all' check (surface in ('all', 'ui', 'api', 'scim', 'webhook', 'sign_in')),
    description text,
    created_by uuid,
    expires_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, api_key_id) references api_keys (tenant_id, id) on delete set null (api_key_id),
    foreign key (tenant_id, service_account_id) references service_accounts (tenant_id, id) on delete set null (service_account_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index ip_allowlists_tenant_idx on ip_allowlists (tenant_id, created_at);
create index ip_allowlists_scope_surface_idx on ip_allowlists (tenant_id, scope, surface);
create trigger ip_allowlists_touch before update on ip_allowlists
    for each row execute function kazmax_touch_updated_at();
alter table ip_allowlists enable row level security;
alter table ip_allowlists force row level security;
create policy ip_allowlists_tenant on ip_allowlists using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- When a second factor is required.
create table mfa_policies (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    required boolean not null default false,
    methods text[] not null default '{totp,webauthn}',
    applies_to_role_ids uuid[] not null default '{}',
    grace_days integer not null default 0,
    remember_device_days integer,
    step_up_actions text[] not null default '{}',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index mfa_policies_tenant_idx on mfa_policies (tenant_id, created_at);
create trigger mfa_policies_touch before update on mfa_policies
    for each row execute function kazmax_touch_updated_at();
alter table mfa_policies enable row level security;
alter table mfa_policies force row level security;
create policy mfa_policies_tenant on mfa_policies using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Outside applications that use the KazmaX API.
create table oauth_clients (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    client_id text not null,
    name text not null,
    redirect_uris text[] not null default '{}',
    client_secret_hash bytea,
    confidential boolean not null default true,
    scopes text[] not null default '{}',
    grant_types text[] not null default '{authorization_code,refresh_token}',
    pkce_required boolean not null default true,
    created_by uuid,
    disabled_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, client_id),
    unique (tenant_id, id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index oauth_clients_tenant_idx on oauth_clients (tenant_id, created_at);
create trigger oauth_clients_touch before update on oauth_clients
    for each row execute function kazmax_touch_updated_at();
alter table oauth_clients enable row level security;
alter table oauth_clients force row level security;
create policy oauth_clients_tenant on oauth_clients using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Grants members gave to OAuth clients; codes and tokens stored as hashes.
create table oauth_grants (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    oauth_client_id uuid not null,
    member_id uuid not null,
    scopes text[] not null default '{}',
    code_hash bytea,
    code_expires_at timestamptz,
    refresh_token_hash bytea,
    access_token_hash bytea,
    expires_at timestamptz,
    last_used_at timestamptz,
    revoked_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, refresh_token_hash),
    unique (tenant_id, id),
    foreign key (tenant_id, oauth_client_id) references oauth_clients (tenant_id, id) on delete cascade,
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete cascade
);
create index oauth_grants_tenant_idx on oauth_grants (tenant_id, created_at);
create index oauth_grants_member_id_idx on oauth_grants (tenant_id, member_id);
create trigger oauth_grants_touch before update on oauth_grants
    for each row execute function kazmax_touch_updated_at();
alter table oauth_grants enable row level security;
alter table oauth_grants force row level security;
create policy oauth_grants_tenant on oauth_grants using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
