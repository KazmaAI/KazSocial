-- 0008_x_accounts: X: developer apps, accounts, tokens (as vault references), monitors, quotas, compliance.

-- An organisation's own X developer app. Its keys are vault references.
create table x_apps (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    workspace_id uuid,
    environment text not null default 'production' check (environment in ('production', 'staging', 'development')),
    api_plan text not null default 'basic' check (api_plan in ('free', 'basic', 'pro', 'enterprise', 'pay_per_use')),
    project_id text,
    client_id text,
    client_secret_ref_id uuid,
    consumer_key_ref_id uuid,
    consumer_secret_ref_id uuid,
    bearer_token_ref_id uuid,
    callback_urls text[] not null default '{}',
    status text not null default 'active' check (status in ('active', 'suspended', 'revoked')),
    capabilities jsonb not null default '{}',
    capabilities_checked_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, client_secret_ref_id) references secret_refs (tenant_id, id) on delete set null (client_secret_ref_id),
    foreign key (tenant_id, consumer_key_ref_id) references secret_refs (tenant_id, id) on delete set null (consumer_key_ref_id),
    foreign key (tenant_id, consumer_secret_ref_id) references secret_refs (tenant_id, id) on delete set null (consumer_secret_ref_id),
    foreign key (tenant_id, bearer_token_ref_id) references secret_refs (tenant_id, id) on delete set null (bearer_token_ref_id)
);
create index x_apps_tenant_idx on x_apps (tenant_id, created_at);
create trigger x_apps_touch before update on x_apps
    for each row execute function kazsocial_touch_updated_at();
alter table x_apps enable row level security;
alter table x_apps force row level security;
create policy x_apps_tenant on x_apps using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- What X alone stores about a connected account. id is that conv_accounts id.
-- network is only x.network, and it must be the account's own network.
-- Handle, name, workspace and the shared status live on conv_accounts.
create table x_account_details (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    network text not null default 'x.network' check (network = 'x.network'),
    x_app_id uuid not null,
    verified_type text,
    x_status text not null default '' check (x_status in ('', 'token_failed', 'suspended', 'locked')),
    auth_kind text not null default 'oauth2_pkce' check (auth_kind in ('oauth2_pkce', 'oauth1a')),
    scopes text[] not null default '{}',
    sensitive boolean not null default false,
    automated_label text not null default 'unknown' check (automated_label in ('present', 'absent', 'unknown')),
    label_checked_at timestamptz,
    managing_handle text,
    protected boolean not null default false,
    connected_by uuid,
    disconnected_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    check (automated_label = 'unknown' or label_checked_at is not null),
    foreign key (tenant_id, id, network) references conv_accounts (tenant_id, id, network) on delete cascade,
    foreign key (tenant_id, x_app_id) references x_apps (tenant_id, id) on delete restrict,
    foreign key (tenant_id, connected_by) references members (tenant_id, id) on delete set null (connected_by)
);
create index x_account_details_tenant_idx on x_account_details (tenant_id, created_at);
create index x_account_details_x_status_idx on x_account_details (tenant_id, x_status);
create trigger x_account_details_touch before update on x_account_details
    for each row execute function kazsocial_touch_updated_at();
alter table x_account_details enable row level security;
alter table x_account_details force row level security;
create policy x_account_details_tenant on x_account_details using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- X tokens of each account: vault references only.
create table x_tokens (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    kind text not null check (kind in ('oauth2_access', 'oauth2_refresh', 'oauth1_access', 'oauth1_access_secret')),
    secret_ref_id uuid not null,
    scopes text[] not null default '{}',
    expires_at timestamptz,
    refreshed_at timestamptz,
    last_used_at timestamptz,
    failure_count integer not null default 0,
    last_failure_code text,
    revoked_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_account_id, kind),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete cascade,
    foreign key (tenant_id, secret_ref_id) references secret_refs (tenant_id, id) on delete restrict
);
create index x_tokens_tenant_idx on x_tokens (tenant_id, created_at);
create index x_tokens_expires_at_idx on x_tokens (tenant_id, expires_at);
create trigger x_tokens_touch before update on x_tokens
    for each row execute function kazsocial_touch_updated_at();
alter table x_tokens enable row level security;
alter table x_tokens force row level security;
create policy x_tokens_tenant on x_tokens using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- X sign-in attempts: the hashed OAuth state and the PKCE verifier as a vault reference; short-lived.
create table x_auth_attempts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_app_id uuid not null,
    workspace_id uuid,
    kind text not null default 'oauth2_pkce' check (kind in ('oauth2_pkce', 'oauth1a')),
    state_hash bytea not null,
    pkce_verifier_ref_id uuid,
    request_token_ref_id uuid,
    redirect_uri text not null,
    requested_scopes text[] not null default '{}',
    status text not null default 'pending' check (status in ('pending', 'completed', 'failed', 'expired')),
    initiated_by uuid,
    x_account_id uuid,
    expires_at timestamptz not null,
    completed_at timestamptz,
    error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, state_hash),
    unique (tenant_id, id),
    foreign key (tenant_id, x_app_id) references x_apps (tenant_id, id) on delete restrict,
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, pkce_verifier_ref_id) references secret_refs (tenant_id, id) on delete set null (pkce_verifier_ref_id),
    foreign key (tenant_id, request_token_ref_id) references secret_refs (tenant_id, id) on delete set null (request_token_ref_id),
    foreign key (tenant_id, initiated_by) references members (tenant_id, id) on delete set null (initiated_by),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete set null (x_account_id)
);
create index x_auth_attempts_tenant_idx on x_auth_attempts (tenant_id, created_at);
create index x_auth_attempts_status_expires_at_idx on x_auth_attempts (tenant_id, status, expires_at);
create trigger x_auth_attempts_touch before update on x_auth_attempts
    for each row execute function kazsocial_touch_updated_at();
alter table x_auth_attempts enable row level security;
alter table x_auth_attempts force row level security;
create policy x_auth_attempts_tenant on x_auth_attempts using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Searches, keywords and account watches. A list is not a kind.
create table x_monitors (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    x_account_id uuid,
    kind text not null check (kind in ('keyword', 'query', 'hashtag', 'cashtag', 'account', 'domain', 'brand', 'trend', 'news')),
    fetch_via text not null default 'search_recent' check (fetch_via in ('search_recent', 'search_all', 'filtered_stream', 'timeline', 'trends', 'news')),
    name text not null,
    query text not null,
    person_id uuid,
    consent_record_id uuid,
    confirmed_by uuid,
    confirmed_at timestamptz,
    language text,
    active boolean not null default true,
    poll_interval_s integer not null default 300 check (poll_interval_s >= 15),
    since_id text,
    last_polled_at timestamptz,
    last_error_code text,
    matched_count bigint not null default 0,
    created_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete set null (x_account_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, consent_record_id) references consent_records (tenant_id, id) on delete set null (consent_record_id),
    foreign key (tenant_id, confirmed_by) references members (tenant_id, id) on delete set null (confirmed_by)
);
create index x_monitors_tenant_idx on x_monitors (tenant_id, created_at);
create index x_monitors_active_last_polled_at_idx on x_monitors (tenant_id, active, last_polled_at);
create trigger x_monitors_touch before update on x_monitors
    for each row execute function kazsocial_touch_updated_at();
alter table x_monitors enable row level security;
alter table x_monitors force row level security;
create policy x_monitors_tenant on x_monitors using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- An account watch is active only with account_watch consent for that person.
-- timeline is only for that kind. No other kind stores a person.
create function kazsocial_guard_x_monitor()
    returns trigger
    language plpgsql
    as $$
declare
    ok boolean;
    activating boolean;
begin
    if NEW.fetch_via = 'timeline' and NEW.kind is distinct from 'account' then
        raise exception 'timeline is only for an account watch';
    end if;
    if NEW.kind is distinct from 'account' and (NEW.person_id is not null or NEW.consent_record_id is not null) then
        raise exception 'only an account watch names a person';
    end if;
    if NEW.active and (NEW.confirmed_by is null or NEW.confirmed_at is null) then
        raise exception 'a monitor needs confirmation';
    end if;
    activating := TG_OP = 'INSERT';
    if TG_OP = 'UPDATE' then
        activating := OLD.active is distinct from true;
    end if;
    if NEW.kind = 'account' and NEW.active and activating then
        ok := kazsocial_private_text_consented(
            NEW.tenant_id, NEW.consent_record_id,
            kazsocial_person_digest(NEW.tenant_id, NEW.person_id),
            'account_watch',
            kazsocial_person_returned_at(NEW.tenant_id, NEW.person_id));
        if not coalesce(ok, false) then
            raise exception 'an account watch needs consent';
        end if;
    end if;
    return NEW;
end;
$$;

create trigger x_monitors_consent
    before insert or update on x_monitors
    for each row execute function kazsocial_guard_x_monitor();

-- Filtered-stream rules registered with X.
create table x_stream_rules (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_app_id uuid not null,
    monitor_id uuid,
    rule_id text,
    value text not null,
    tag text,
    status text not null default 'pending' check (status in ('pending', 'active', 'removed', 'invalid')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_app_id, rule_id),
    unique (tenant_id, id),
    foreign key (tenant_id, x_app_id) references x_apps (tenant_id, id) on delete restrict,
    foreign key (tenant_id, monitor_id) references x_monitors (tenant_id, id) on delete set null (monitor_id)
);
create index x_stream_rules_tenant_idx on x_stream_rules (tenant_id, created_at);
create trigger x_stream_rules_touch before update on x_stream_rules
    for each row execute function kazsocial_touch_updated_at();
alter table x_stream_rules enable row level security;
alter table x_stream_rules force row level security;
create policy x_stream_rules_tenant on x_stream_rules using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Account Activity webhooks registered with X and the accounts subscribed.
create table x_webhook_subscriptions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_app_id uuid not null,
    x_account_id uuid,
    webhook_id text,
    url text not null,
    status text not null default 'pending' check (status in ('pending', 'valid', 'invalid', 'removed')),
    last_crc_at timestamptz,
    subscribed_at timestamptz,
    removed_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_app_id, webhook_id),
    unique (tenant_id, id),
    foreign key (tenant_id, x_app_id) references x_apps (tenant_id, id) on delete restrict,
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete set null (x_account_id)
);
create index x_webhook_subscriptions_tenant_idx on x_webhook_subscriptions (tenant_id, created_at);
create trigger x_webhook_subscriptions_touch before update on x_webhook_subscriptions
    for each row execute function kazsocial_touch_updated_at();
alter table x_webhook_subscriptions enable row level security;
alter table x_webhook_subscriptions force row level security;
create policy x_webhook_subscriptions_tenant on x_webhook_subscriptions using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Counted use against X's rate limits and caps; it never talks to X itself.
create table x_quota_ledger (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_app_id uuid,
    x_account_id uuid,
    endpoint text not null,
    kind text not null check (kind in ('rate_limit', 'post_cap', 'read_cap', 'app_cap')),
    window_start timestamptz not null,
    window_end timestamptz not null,
    used integer not null default 0,
    reserved integer not null default 0,
    quota integer,
    remaining integer,
    reset_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check (window_end > window_start),
    unique (tenant_id, id),
    foreign key (tenant_id, x_app_id) references x_apps (tenant_id, id) on delete set null (x_app_id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete set null (x_account_id)
);
create index x_quota_ledger_tenant_idx on x_quota_ledger (tenant_id, created_at);
create index x_quota_ledger_endpoint_window_end_idx on x_quota_ledger (tenant_id, endpoint, window_end);
create index x_quota_ledger_x_account_id_window_end_idx on x_quota_ledger (tenant_id, x_account_id, window_end);
create trigger x_quota_ledger_touch before update on x_quota_ledger
    for each row execute function kazsocial_touch_updated_at();
alter table x_quota_ledger enable row level security;
alter table x_quota_ledger force row level security;
create policy x_quota_ledger_tenant on x_quota_ledger using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Snapshots of the project's X API usage and cap.
create table x_usage_snapshots (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_app_id uuid not null,
    taken_at timestamptz not null,
    project_usage bigint,
    project_cap bigint,
    cap_reset_day integer,
    daily jsonb not null default '{}',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, x_app_id) references x_apps (tenant_id, id) on delete restrict
);
create index x_usage_snapshots_tenant_idx on x_usage_snapshots (tenant_id, created_at);
create index x_usage_snapshots_x_app_id_taken_at_idx on x_usage_snapshots (tenant_id, x_app_id, taken_at);
create trigger x_usage_snapshots_touch before update on x_usage_snapshots
    for each row execute function kazsocial_touch_updated_at();
alter table x_usage_snapshots enable row level security;
alter table x_usage_snapshots force row level security;
create policy x_usage_snapshots_tenant on x_usage_snapshots using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- X batch compliance jobs; their short-lived upload and download addresses are never stored.
create table x_compliance_jobs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_app_id uuid not null,
    job_id text not null,
    kind text not null check (kind in ('tweets', 'users')),
    status text not null default 'created' check (status in ('created', 'in_progress', 'complete', 'expired', 'failed')),
    resumable boolean not null default false,
    upload_expires_at timestamptz,
    download_expires_at timestamptz,
    ids_submitted integer,
    results_received integer,
    applied_at timestamptz,
    error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_app_id, job_id),
    unique (tenant_id, id),
    foreign key (tenant_id, x_app_id) references x_apps (tenant_id, id) on delete restrict
);
create index x_compliance_jobs_tenant_idx on x_compliance_jobs (tenant_id, created_at);
create index x_compliance_jobs_status_idx on x_compliance_jobs (tenant_id, status);
create trigger x_compliance_jobs_touch before update on x_compliance_jobs
    for each row execute function kazsocial_touch_updated_at();
alter table x_compliance_jobs enable row level security;
alter table x_compliance_jobs force row level security;
create policy x_compliance_jobs_tenant on x_compliance_jobs using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
