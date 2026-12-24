-- What this module keeps: ids, times and vault references. No person's words.
create table youtube_tokens (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    refresh_ref uuid not null,
    purge boolean not null default false,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, account_id)
);
alter table youtube_tokens enable row level security;
alter table youtube_tokens force row level security;
create policy youtube_tokens_tenant on youtube_tokens
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create table youtube_comments (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    version timestamptz not null,
    checked_at timestamptz not null,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, account_id, external_id)
);
alter table youtube_comments enable row level security;
alter table youtube_comments force row level security;
create policy youtube_comments_tenant on youtube_comments
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- external_id is the comment that was answered; digest is of our own reply.
create table youtube_sends (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    digest uuid not null,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id)
);
alter table youtube_sends enable row level security;
alter table youtube_sends force row level security;
create policy youtube_sends_tenant on youtube_sends
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create table youtube_oauth (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    redirect_ref uuid not null,
    expires_at timestamptz not null
);
alter table youtube_oauth enable row level security;
alter table youtube_oauth force row level security;
create policy youtube_oauth_tenant on youtube_oauth
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Once the core has recorded a deletion, the comment is no longer tracked.
create function kazsocial_youtube_on_network_deletion()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.lifted_at is null and NEW.subject = 'content' then
        delete from youtube_comments
            where tenant_id = NEW.tenant_id
              and account_id = NEW.account_id
              and external_id = NEW.external_id;
    end if;
    return NEW;
end;
$$;

create trigger youtube_network_deletions
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_youtube_on_network_deletion();
