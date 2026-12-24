-- 0035_poll_schedule: when each polled account is read next, and who reads it.
--
-- A claim is taken with the database's clock and ends by itself, so two workers
-- never poll one account at once and the next time survives a restart.

create table conv_poll_schedule (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    next_poll_at timestamptz not null,
    claim_id uuid,
    claim_expires_at timestamptz,
    failures integer not null default 0 check (failures >= 0),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check ((claim_id is null) = (claim_expires_at is null)),
    unique (tenant_id, account_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index conv_poll_schedule_tenant_idx on conv_poll_schedule (tenant_id, created_at);
create index conv_poll_schedule_due_idx on conv_poll_schedule (tenant_id, next_poll_at);
create trigger conv_poll_schedule_touch before update on conv_poll_schedule
    for each row execute function kazsocial_touch_updated_at();
alter table conv_poll_schedule enable row level security;
alter table conv_poll_schedule force row level security;
create policy conv_poll_schedule_tenant on conv_poll_schedule using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
