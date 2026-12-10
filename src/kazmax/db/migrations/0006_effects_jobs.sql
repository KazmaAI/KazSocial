-- 0006_effects_jobs: Effects and jobs: the effect journal, idempotency keys, the job queue and leases.
-- Claiming jobs spans tenants. Workers claim through the dispatcher role (BYPASSRLS, allowed only
-- the claim functions), which hands out (tenant_id, id) pairs; each job then runs in a transaction
-- bound to its own tenant.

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
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index effect_journal_tenant_idx on effect_journal (tenant_id, created_at);
create index effect_journal_status_created_at_idx on effect_journal (tenant_id, status, created_at);
create index effect_journal_kind_created_at_idx on effect_journal (tenant_id, kind, created_at);
create trigger effect_journal_touch before update on effect_journal
    for each row execute function kazmax_touch_updated_at();
alter table effect_journal enable row level security;
alter table effect_journal force row level security;
create policy effect_journal_tenant on effect_journal using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table idempotency_keys enable row level security;
alter table idempotency_keys force row level security;
create policy idempotency_keys_tenant on idempotency_keys using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- The durable job queue. Every job runs under its tenant.
create table jobs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    queue text not null default 'default',
    kind text not null,
    lane text not null default 'default' check (lane in ('interactive', 'default', 'bulk', 'maintenance')),
    priority integer not null default 0,
    payload jsonb not null default '{}',
    status text not null default 'queued' check (status in ('queued', 'running', 'succeeded', 'retrying', 'dead', 'cancelled')),
    attempts integer not null default 0,
    max_attempts integer not null default 5 check (max_attempts > 0),
    run_after timestamptz not null default now(),
    locked_by text,
    lease_until timestamptz,
    heartbeat_at timestamptz,
    idempotency_key text,
    timeout_s integer not null default 300,
    last_error_code text,
    cancel_requested boolean not null default false,
    finished_at timestamptz,
    parent_job_id uuid,
    trace_id text,
    result jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, parent_job_id) references jobs (tenant_id, id) on delete set null (parent_job_id)
);
create index jobs_tenant_idx on jobs (tenant_id, created_at);
create index jobs_status_run_after_idx on jobs (tenant_id, status, run_after);
create index jobs_kind_created_at_idx on jobs (tenant_id, kind, created_at);
create unique index jobs_idempotency_idx on jobs (tenant_id, idempotency_key) where idempotency_key is not null;
create index jobs_claim_idx on jobs (queue, lane, priority desc, run_after) where status in ('queued', 'retrying');
create index jobs_lease_idx on jobs (lease_until) where status = 'running';
create trigger jobs_touch before update on jobs
    for each row execute function kazmax_touch_updated_at();
alter table jobs enable row level security;
alter table jobs force row level security;
create policy jobs_tenant on jobs using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Each attempt of a job: worker, timing and outcome.
create table job_attempts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    job_id uuid not null,
    attempt integer not null,
    worker_id text not null,
    started_at timestamptz not null,
    finished_at timestamptz,
    outcome text check (outcome in ('succeeded', 'failed', 'timed_out', 'released', 'lost')),
    error_code text,
    detail text,
    duration_ms integer,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, job_id, attempt),
    unique (tenant_id, id),
    foreign key (tenant_id, job_id) references jobs (tenant_id, id) on delete cascade
);
create index job_attempts_tenant_idx on job_attempts (tenant_id, created_at);
create trigger job_attempts_touch before update on job_attempts
    for each row execute function kazmax_touch_updated_at();
alter table job_attempts enable row level security;
alter table job_attempts force row level security;
create policy job_attempts_tenant on job_attempts using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Jobs that used up their attempts, kept for a person.
create table dead_letters (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    job_id uuid,
    queue text not null,
    kind text not null,
    payload jsonb not null default '{}',
    attempts integer not null,
    error_code text not null,
    detail text not null default '',
    dead_at timestamptz not null default now(),
    requeued_at timestamptz,
    requeued_job_id uuid,
    discarded_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, job_id) references jobs (tenant_id, id) on delete set null (job_id),
    foreign key (tenant_id, requeued_job_id) references jobs (tenant_id, id) on delete set null (requeued_job_id)
);
create index dead_letters_tenant_idx on dead_letters (tenant_id, created_at);
create index dead_letters_dead_at_idx on dead_letters (tenant_id, dead_at);
create trigger dead_letters_touch before update on dead_letters
    for each row execute function kazmax_touch_updated_at();
alter table dead_letters enable row level security;
alter table dead_letters force row level security;
create policy dead_letters_tenant on dead_letters using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Named leases for singleton work per tenant, with fencing tokens. Install-wide leaders use advisory locks.
create table leases (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    holder text not null,
    fencing_token bigint not null default 1,
    acquired_at timestamptz not null default now(),
    expires_at timestamptz not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id)
);
create index leases_tenant_idx on leases (tenant_id, created_at);
create index leases_expires_at_idx on leases (tenant_id, expires_at);
create trigger leases_touch before update on leases
    for each row execute function kazmax_touch_updated_at();
alter table leases enable row level security;
alter table leases force row level security;
create policy leases_tenant on leases using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
