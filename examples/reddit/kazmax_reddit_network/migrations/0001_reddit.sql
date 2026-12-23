-- Reddit's own tables. None holds a person's words: only ids, times, vault
-- references and a kind the database limits to two literals.

create table reddit_tokens (
    id uuid primary key default gen_random_uuid(),
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    client_secret_ref uuid not null,
    refresh_token_ref uuid not null,
    access_token_ref uuid,
    expires_at double precision,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, account_id)
);
alter table reddit_tokens enable row level security;
alter table reddit_tokens force row level security;
create policy reddit_tokens_tenant on reddit_tokens
    using (tenant_id = current_setting('kazmax.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Comments the intake handed over, so an edit or a deletion can be found by
-- asking again. next_seq is the cursor that carries the newest report.
create table reddit_watched (
    id uuid primary key default gen_random_uuid(),
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    kind text not null check (kind in ('reddit.mention', 'reddit.comment_reply')),
    edited_at double precision,
    next_edited_at double precision,
    next_seq bigint,
    gone boolean not null default false,
    checked_at double precision not null default 0,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, account_id, external_id)
);
alter table reddit_watched enable row level security;
alter table reddit_watched force row level security;
create policy reddit_watched_tenant on reddit_watched
    using (tenant_id = current_setting('kazmax.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- external_id is the Reddit user's fullname (t2_...), never a handle.
create table reddit_opted_out (
    id uuid primary key default gen_random_uuid(),
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, account_id, external_id)
);
alter table reddit_opted_out enable row level security;
alter table reddit_opted_out force row level security;
create policy reddit_opted_out_tenant on reddit_opted_out
    using (tenant_id = current_setting('kazmax.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- id is the effect journal's id; external_id is the comment being answered.
-- Written before the request leaves, so reconcile knows what to look for.
create table reddit_sends (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id)
);
alter table reddit_sends enable row level security;
alter table reddit_sends force row level security;
create policy reddit_sends_tenant on reddit_sends
    using (tenant_id = current_setting('kazmax.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
