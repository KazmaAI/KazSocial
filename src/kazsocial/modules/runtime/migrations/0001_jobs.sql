-- 0001_jobs: when each periodic job is next due for each organisation, and who holds it.

create table runtime_jobs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    job text not null,
    next_at timestamptz not null default now(),
    leased_until timestamptz,
    bookmark text not null default '',
    failures integer not null default 0,
    last_error text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, job),
    unique (tenant_id, id)
);
create index runtime_jobs_tenant_idx on runtime_jobs (tenant_id, created_at);
create trigger runtime_jobs_touch before update on runtime_jobs
    for each row execute function kazsocial_touch_updated_at();
alter table runtime_jobs enable row level security;
alter table runtime_jobs force row level security;
create policy runtime_jobs_tenant on runtime_jobs using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
