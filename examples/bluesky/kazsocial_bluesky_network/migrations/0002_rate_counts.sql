-- Requests counted against the platform's rate limits, per account, in the
-- database so that two processes share one count. One row per bucket and
-- window: the points spent in the hour and in the day, and the requests in the
-- five minutes. The platform row holds what the platform's own headers said.

create table bluesky_rate_counts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    bucket text not null
        check (bucket in ('points_hour', 'points_day', 'requests_5_min', 'platform')),
    window_start timestamptz not null,
    used integer not null default 0 check (used >= 0),
    limit_now integer check (limit_now is null or limit_now >= 0),
    blocked_until timestamptz,
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id, bucket, window_start),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id)
        on delete cascade
);
create index bluesky_rate_counts_tenant_idx on bluesky_rate_counts (tenant_id, account_id);
alter table bluesky_rate_counts enable row level security;
alter table bluesky_rate_counts force row level security;
create policy bluesky_rate_counts_tenant on bluesky_rate_counts
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
