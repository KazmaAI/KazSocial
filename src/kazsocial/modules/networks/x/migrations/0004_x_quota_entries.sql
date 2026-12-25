-- 0004_x_quota_entries: X: the post ledger, one row per post.
--
-- ``x_quota_ledger`` keeps one row per window with a count (rate limits and
-- caps). The post ledger needs one row per post: reserve, confirm, release,
-- duplicates and deleted posts still count. That row lives here, together with
-- the account's read counts and its local quota policy.
-- Everything here is KazSocial's own count; the adapter never talks to X.

-- One row per reserved or counted post. A reserved row holds a slot before the
-- post is sent; confirm marks it used, release gives the slot back, and a
-- deleted post keeps its row so it still counts. A reserved row past its
-- expires_at no longer counts against the caps; nothing rewrites it.
create table x_quota_entries (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    kind text not null check (kind in ('post', 'reply', 'quote', 'thread_item', 'poll', 'community_post', 'article', 'repost', 'edit')),
    text_hash text not null default '',
    state text not null check (state in ('reserved', 'confirmed', 'released')),
    reserved_at timestamptz,
    expires_at timestamptz,
    confirmed_at timestamptz,
    released_at timestamptz,
    post text,
    publication_id uuid,
    deleted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check (state <> 'reserved' or expires_at is not null),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete cascade
);
create index x_quota_entries_tenant_idx on x_quota_entries (tenant_id, created_at);
create index x_quota_entries_account_idx on x_quota_entries (tenant_id, x_account_id, state, created_at);
create index x_quota_entries_duplicate_idx on x_quota_entries (tenant_id, x_account_id, text_hash, created_at);
-- One post is counted once: by its reservation, or as found on X.
create unique index x_quota_entries_post_once_idx on x_quota_entries (tenant_id, x_account_id, post)
    where post is not null and state <> 'released';
create trigger x_quota_entries_touch before update on x_quota_entries
    for each row execute function kazsocial_touch_updated_at();
alter table x_quota_entries enable row level security;
alter table x_quota_entries force row level security;
create policy x_quota_entries_tenant on x_quota_entries using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Counts of posts read, per account and operation, for plans that bill reads.
create table x_quota_reads (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    operation_id text not null,
    units integer not null default 0 check (units >= 0),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete cascade
);
create index x_quota_reads_tenant_idx on x_quota_reads (tenant_id, created_at);
create index x_quota_reads_account_idx on x_quota_reads (tenant_id, x_account_id, created_at);
create trigger x_quota_reads_touch before update on x_quota_reads
    for each row execute function kazsocial_touch_updated_at();
alter table x_quota_reads enable row level security;
alter table x_quota_reads force row level security;
create policy x_quota_reads_tenant on x_quota_reads using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- An account's local quota caps, as set through XQuotaPort.set_quota_policy.
create table x_quota_policies (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    posts_per_24h integer,
    posts_per_month integer,
    reads_per_month integer,
    near_limit_ratio double precision not null default 0.8,
    reservation_ttl interval not null default interval '10 minutes',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, x_account_id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete cascade,
    check (posts_per_24h is null or posts_per_24h >= 0),
    check (posts_per_month is null or posts_per_month >= 0),
    check (reads_per_month is null or reads_per_month >= 0),
    check (near_limit_ratio > 0 and near_limit_ratio <= 1),
    check (reservation_ttl > interval '0')
);
create index x_quota_policies_tenant_idx on x_quota_policies (tenant_id, created_at);
create trigger x_quota_policies_touch before update on x_quota_policies
    for each row execute function kazsocial_touch_updated_at();
alter table x_quota_policies enable row level security;
alter table x_quota_policies force row level security;
create policy x_quota_policies_tenant on x_quota_policies using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
