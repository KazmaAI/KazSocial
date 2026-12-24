-- 0001_tenancy: Tenancy: departments, workspaces, members, roles, invitations, settings and flags.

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
create trigger users_touch before update on users for each row execute function kazsocial_touch_updated_at();

-- A tree of departments under the organisation.
create table org_units (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    parent_id uuid,
    code text,
    name_en text not null,
    name_ar text not null,
    kind text not null default 'department' check (kind in ('ministry', 'authority', 'agency', 'sector', 'department', 'division', 'section', 'office', 'branch', 'team', 'other')),
    path text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, code),
    unique (tenant_id, id),
    foreign key (tenant_id, parent_id) references org_units (tenant_id, id) on delete set null (parent_id)
);
create index org_units_tenant_idx on org_units (tenant_id, created_at);
create index org_units_parent_id_idx on org_units (tenant_id, parent_id);
create index org_units_path_idx on org_units (tenant_id, path);
create trigger org_units_touch before update on org_units
    for each row execute function kazsocial_touch_updated_at();
alter table org_units enable row level security;
alter table org_units force row level security;
create policy org_units_tenant on org_units using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Workspaces: where X accounts, drafts and people meet.
create table workspaces (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    org_unit_id uuid,
    slug text not null,
    name_en text not null,
    name_ar text not null,
    status text not null default 'active' check (status in ('active', 'archived', 'suspended')),
    default_locale text not null default 'en' check (default_locale in ('en', 'ar')),
    timezone text not null default 'UTC',
    calendar text not null default 'gregorian' check (calendar in ('gregorian', 'hijri_umm_al_qura', 'hijri_civil', 'hijri_tabular', 'hijri_announced')),
    archived_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, slug),
    unique (tenant_id, id),
    foreign key (tenant_id, org_unit_id) references org_units (tenant_id, id) on delete set null (org_unit_id)
);
create index workspaces_tenant_idx on workspaces (tenant_id, created_at);
create trigger workspaces_touch before update on workspaces
    for each row execute function kazsocial_touch_updated_at();
alter table workspaces enable row level security;
alter table workspaces force row level security;
create policy workspaces_tenant on workspaces using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Roles, built-in (seeded into every tenant) and custom.
create table roles (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    key text not null,
    name_en text not null,
    name_ar text not null,
    description_en text,
    description_ar text,
    builtin boolean not null default false,
    scope text not null default 'workspace' check (scope in ('tenant', 'workspace')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, key),
    unique (tenant_id, id)
);
create index roles_tenant_idx on roles (tenant_id, created_at);
create trigger roles_touch before update on roles
    for each row execute function kazsocial_touch_updated_at();
alter table roles enable row level security;
alter table roles force row level security;
create policy roles_tenant on roles using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The permissions each role grants.
create table role_permissions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    role_id uuid not null,
    permission text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, role_id, permission),
    unique (tenant_id, id),
    foreign key (tenant_id, role_id) references roles (tenant_id, id) on delete cascade
);
create index role_permissions_tenant_idx on role_permissions (tenant_id, created_at);
create trigger role_permissions_touch before update on role_permissions
    for each row execute function kazsocial_touch_updated_at();
alter table role_permissions enable row level security;
alter table role_permissions force row level security;
create policy role_permissions_tenant on role_permissions using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- People of the organisation, each a global user.
create table members (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    user_id uuid not null references users (id) on delete restrict,
    status text not null default 'invited' check (status in ('invited', 'active', 'suspended', 'removed')),
    kind text not null default 'staff' check (kind in ('staff', 'contractor', 'agency_partner', 'guest')),
    display_name text,
    email text,
    org_unit_id uuid,
    job_title text,
    joined_at timestamptz,
    removed_at timestamptz,
    last_active_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, user_id),
    unique (tenant_id, id),
    foreign key (tenant_id, org_unit_id) references org_units (tenant_id, id) on delete set null (org_unit_id)
);
create index members_tenant_idx on members (tenant_id, created_at);
create index members_status_idx on members (tenant_id, status);
create trigger members_touch before update on members
    for each row execute function kazsocial_touch_updated_at();
alter table members enable row level security;
alter table members force row level security;
create policy members_tenant on members using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Role grants (authz RoleGrant): a role held by a member, service account, API key or directory group, at
-- the organisation, an org unit, a workspace or an X account, under conditions.
create table member_roles (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    principal_kind text not null default 'member' check (principal_kind in ('member', 'service_account', 'api_key', 'directory_group')),
    member_id uuid,
    principal_id uuid,
    directory_group text,
    role_id uuid not null,
    scope_kind text not null default 'tenant' check (scope_kind in ('tenant', 'org_unit', 'workspace', 'account')),
    scope_id uuid,
    conditions jsonb not null default '[]',
    granted_by uuid,
    expires_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check ((principal_kind = 'member' and member_id is not null) or (principal_kind in ('service_account', 'api_key') and principal_id is not null) or (principal_kind = 'directory_group' and directory_group is not null)),
    check ((scope_kind = 'tenant') = (scope_id is null)),
    unique (tenant_id, id),
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete cascade,
    foreign key (tenant_id, role_id) references roles (tenant_id, id) on delete restrict,
    foreign key (tenant_id, granted_by) references members (tenant_id, id) on delete set null (granted_by)
);
create index member_roles_tenant_idx on member_roles (tenant_id, created_at);
create index member_roles_member_id_idx on member_roles (tenant_id, member_id);
create index member_roles_role_id_idx on member_roles (tenant_id, role_id);
create index member_roles_scope_kind_scope_id_idx on member_roles (tenant_id, scope_kind, scope_id);
create unique index member_roles_grant_idx on member_roles (tenant_id, principal_kind, coalesce(member_id, principal_id, '00000000-0000-0000-0000-000000000000'::uuid), coalesce(directory_group, ''), role_id, scope_kind, coalesce(scope_id, '00000000-0000-0000-0000-000000000000'::uuid));
create trigger member_roles_touch before update on member_roles
    for each row execute function kazsocial_touch_updated_at();
alter table member_roles enable row level security;
alter table member_roles force row level security;
create policy member_roles_tenant on member_roles using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Whether an active member holds a permission through a role that has not expired.
-- The grant is tenant-wide, or its scope matches the workspace, account or org unit
-- the caller passes. A null scope argument matches no scoped grant. Conditions other
-- than an empty list cannot be evaluated here and do not count. Always true or false.
-- This function does not name another module. Delegations are not read here.
create function kazsocial_member_may(
    p_tenant uuid, p_member uuid, p_permission text,
    p_workspace uuid default null, p_account uuid default null, p_org_unit uuid default null)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from member_roles g
        join role_permissions p
          on p.tenant_id = g.tenant_id and p.role_id = g.role_id
        join members m
          on m.tenant_id = g.tenant_id and m.id = g.member_id
        where g.tenant_id = p_tenant
          and g.member_id = p_member
          and g.principal_kind = 'member'
          and m.status = 'active'
          and p.permission = p_permission
          and (g.expires_at is null or g.expires_at > now())
          and g.conditions = '[]'::jsonb
          and (
              g.scope_kind = 'tenant'
              or (g.scope_kind = 'workspace' and p_workspace is not null
                  and g.scope_id = p_workspace)
              or (g.scope_kind = 'account' and p_account is not null
                  and g.scope_id = p_account)
              or (g.scope_kind = 'org_unit' and p_org_unit is not null
                  and g.scope_id = p_org_unit)
          )
    );
$$;

create function kazsocial_member_active(p_tenant uuid, p_member uuid)
    returns boolean
    language sql
    stable
    as $$
    select coalesce(
        (select status = 'active' from members
         where tenant_id = p_tenant and id = p_member),
        false);
$$;

create function kazsocial_role_may(p_tenant uuid, p_role uuid, p_permission text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from role_permissions
        where tenant_id = p_tenant and role_id = p_role and permission = p_permission);
$$;

-- Whether an active member holds this role now, unexpired, with no condition
-- this function cannot evaluate, in a scope that covers the request. A lent
-- role is not a hold: delegations are not read here, so a lent role cannot
-- be lent again. Always true or false.
create function kazsocial_member_holds_role(
    p_tenant uuid, p_member uuid, p_role uuid,
    p_workspace uuid default null, p_account uuid default null, p_org_unit uuid default null)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from member_roles g
        join members m
          on m.tenant_id = g.tenant_id and m.id = g.member_id
        where g.tenant_id = p_tenant
          and g.member_id = p_member
          and g.role_id = p_role
          and g.principal_kind = 'member'
          and m.status = 'active'
          and (g.expires_at is null or g.expires_at > now())
          and g.conditions = '[]'::jsonb
          and (
              g.scope_kind = 'tenant'
              or (g.scope_kind = 'workspace' and p_workspace is not null
                  and g.scope_id = p_workspace)
              or (g.scope_kind = 'account' and p_account is not null
                  and g.scope_id = p_account)
              or (g.scope_kind = 'org_unit' and p_org_unit is not null
                  and g.scope_id = p_org_unit)
          )
    );
$$;

create function kazsocial_workspace_org_unit(p_tenant uuid, p_workspace uuid)
    returns uuid
    language sql
    stable
    as $$
    select org_unit_id from workspaces
    where tenant_id = p_tenant and id = p_workspace;
$$;

-- Invitations to join, by email, with a hashed token.
create table invitations (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    kind text not null default 'email' check (kind in ('email', 'link')),
    email text,
    email_folded text,
    role_keys text[] not null,
    uses_left integer not null default 1 check (uses_left >= 0),
    workspace_id uuid,
    invited_by uuid,
    token_hash bytea not null,
    status text not null default 'pending' check (status in ('pending', 'accepted', 'revoked', 'expired')),
    expires_at timestamptz not null,
    accepted_at timestamptz,
    accepted_member_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check (kind <> 'email' or email is not null),
    unique (tenant_id, token_hash),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, invited_by) references members (tenant_id, id) on delete set null (invited_by),
    foreign key (tenant_id, accepted_member_id) references members (tenant_id, id) on delete set null (accepted_member_id)
);
create index invitations_tenant_idx on invitations (tenant_id, created_at);
create index invitations_email_folded_idx on invitations (tenant_id, email_folded);
create trigger invitations_touch before update on invitations
    for each row execute function kazsocial_touch_updated_at();
alter table invitations enable row level security;
alter table invitations force row level security;
create policy invitations_tenant on invitations using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Email domains the organisation has proved it owns.
create table tenant_domains (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    domain text not null,
    verification_method text not null default 'dns_txt' check (verification_method in ('dns_txt', 'http_file', 'admin_email')),
    verification_token_hash bytea,
    status text not null default 'pending' check (status in ('pending', 'verified', 'failed', 'expired')),
    verified_at timestamptz,
    join_policy text not null default 'off' check (join_policy in ('off', 'request', 'automatic')),
    default_role_key text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, domain),
    unique (tenant_id, id)
);
create index tenant_domains_tenant_idx on tenant_domains (tenant_id, created_at);
create unique index tenant_domains_verified_idx on tenant_domains (domain) where verified_at is not null;
create trigger tenant_domains_touch before update on tenant_domains
    for each row execute function kazsocial_touch_updated_at();
alter table tenant_domains enable row level security;
alter table tenant_domains force row level security;
create policy tenant_domains_tenant on tenant_domains using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Organisation-level settings. A secret is only ever a secret:// reference.
create table tenant_settings (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    key text not null,
    value jsonb not null,
    updated_by uuid,
    version integer not null default 1,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, key),
    unique (tenant_id, id),
    foreign key (tenant_id, updated_by) references members (tenant_id, id) on delete set null (updated_by)
);
create index tenant_settings_tenant_idx on tenant_settings (tenant_id, created_at);
create trigger tenant_settings_touch before update on tenant_settings
    for each row execute function kazsocial_touch_updated_at();
alter table tenant_settings enable row level security;
alter table tenant_settings force row level security;
create policy tenant_settings_tenant on tenant_settings using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- One integer setting, or null when it is missing or not a whole number.
-- Other modules call this. They do not select tenant_settings.
create function kazsocial_tenant_setting_int(p_tenant uuid, p_key text)
    returns integer
    language sql
    stable
    as $$
    select case
        when jsonb_typeof(value) = 'number'
         and (value #>> '{}') ~ '^[0-9]+$'
         and (value #>> '{}')::numeric <= 2147483647
            then (value #>> '{}')::int
        else null
    end
    from tenant_settings
    where tenant_id = p_tenant and key = p_key;
$$;

-- Workspace-level settings that override the organisation's.
create table workspace_settings (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    key text not null,
    value jsonb not null,
    updated_by uuid,
    version integer not null default 1,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, workspace_id, key),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete cascade,
    foreign key (tenant_id, updated_by) references members (tenant_id, id) on delete set null (updated_by)
);
create index workspace_settings_tenant_idx on workspace_settings (tenant_id, created_at);
create trigger workspace_settings_touch before update on workspace_settings
    for each row execute function kazsocial_touch_updated_at();
alter table workspace_settings enable row level security;
alter table workspace_settings force row level security;
create policy workspace_settings_tenant on workspace_settings using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Feature flags, for the organisation or one workspace.
create table feature_flags (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    key text not null,
    workspace_id uuid,
    enabled boolean not null default false,
    rollout_percent smallint not null default 100 check (rollout_percent between 0 and 100),
    variant text,
    rules jsonb not null default '{}',
    updated_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, updated_by) references members (tenant_id, id) on delete set null (updated_by)
);
create index feature_flags_tenant_idx on feature_flags (tenant_id, created_at);
create unique index feature_flags_key_idx on feature_flags (tenant_id, key, coalesce(workspace_id, '00000000-0000-0000-0000-000000000000'::uuid));
create trigger feature_flags_touch before update on feature_flags
    for each row execute function kazsocial_touch_updated_at();
alter table feature_flags enable row level security;
alter table feature_flags force row level security;
create policy feature_flags_tenant on feature_flags using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Each member's language, theme, numerals, time zone and calendar.
create table member_preferences (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    member_id uuid not null,
    locale text not null default 'en' check (locale in ('en', 'ar')),
    theme text not null default 'system' check (theme in ('system', 'light', 'dark', 'high_contrast')),
    numerals text not null default 'latn' check (numerals in ('latn', 'arab', 'arabext')),
    timezone text not null default 'UTC',
    calendar text not null default 'gregorian' check (calendar in ('gregorian', 'hijri_umm_al_qura', 'hijri_civil', 'hijri_tabular', 'hijri_announced')),
    date_format text,
    reduced_motion boolean not null default false,
    notification_channel text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, member_id),
    unique (tenant_id, id),
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete cascade
);
create index member_preferences_tenant_idx on member_preferences (tenant_id, created_at);
create trigger member_preferences_touch before update on member_preferences
    for each row execute function kazsocial_touch_updated_at();
alter table member_preferences enable row level security;
alter table member_preferences force row level security;
create policy member_preferences_tenant on member_preferences using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
