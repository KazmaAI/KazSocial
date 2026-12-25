-- 0020_streams: the chat connections a worker holds open, who holds each, and
-- where each resumes. A claim is taken with the database's clock and ends by
-- itself, so two workers never read one connection at once.

create table channel_streams (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    connection_id uuid not null,
    cursor text,
    next_at timestamptz not null default now(),
    claim_id uuid,
    claim_expires_at timestamptz,
    failures integer not null default 0 check (failures >= 0),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check ((claim_id is null) = (claim_expires_at is null)),
    unique (tenant_id, connection_id),
    unique (tenant_id, id),
    foreign key (tenant_id, connection_id)
        references channel_connections (tenant_id, id) on delete cascade
);
create index channel_streams_tenant_idx on channel_streams (tenant_id, created_at);
create trigger channel_streams_touch before update on channel_streams
    for each row execute function kazsocial_touch_updated_at();
alter table channel_streams enable row level security;
alter table channel_streams force row level security;
create policy channel_streams_tenant on channel_streams
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
