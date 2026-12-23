-- Notes this network stores. A deletion on the network clears the text.
-- The trigger listens for kind and lifted_at. lifted_at alone is not enough:
-- a statement that only sets kind would not fire it.

create table line_notes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    body text not null default '',
    cleared_at timestamptz,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, id)
);
alter table line_notes enable row level security;
alter table line_notes force row level security;
create policy line_notes_tenant on line_notes
    using (tenant_id = current_setting('kazmax.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

insert into conv_private_kinds (id, kind)
    values ('debf0bf1-1cdb-4a7b-80a2-baba5345bfc3', 'line.message'),
           ('6b0f6c1e-4a7d-4f7e-9d5b-2f4c7a1e9b31', 'line.follow'),
           ('c3a9d2b8-7e14-4a55-8c60-91f2d4b6a7e2', 'line.unfollow');

-- One identity: tenant, account, subject, external id. Lengths stop a colon
-- inside an id from matching a different identity. The note write and the
-- content tombstone both take it before they read the other row.
create function kazmax_line_content_lock(
    p_tenant uuid, p_account uuid, p_subject text, p_external text)
    returns void
    language plpgsql
    as $$
begin
    perform pg_advisory_xact_lock(hashtextextended(
        'kazmax-content|'
        || length(p_tenant::text) || '|' || p_tenant::text || '|'
        || length(p_account::text) || '|' || p_account::text || '|'
        || length(p_subject) || '|' || p_subject || '|'
        || length(p_external) || '|' || p_external, 0));
end;
$$;

create function kazmax_line_on_network_deletion()
    returns trigger
    language plpgsql
    as $$
begin
    -- A lift writes nothing back. A kind-only update leaves lifted_at null,
    -- including when the row was never lifted, and that update clears the copy.
    if NEW.lifted_at is not null then
        return NEW;
    end if;
    -- A person and a post can share an external id. Notes are content.
    if NEW.subject is distinct from 'content' then
        return NEW;
    end if;
    perform kazmax_line_content_lock(
        NEW.tenant_id, NEW.account_id, NEW.subject, NEW.external_id);
    update line_notes
        set body = '', cleared_at = now()
        where tenant_id = NEW.tenant_id
          and account_id = NEW.account_id
          and external_id = NEW.external_id;
    return NEW;
end;
$$;

create trigger line_network_deletions
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazmax_line_on_network_deletion();

-- An active tombstone refuses text. Clearing the copy to '' is allowed.
create function kazmax_line_refuse_tombstone_text()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.body <> '' then
        perform kazmax_line_content_lock(
            NEW.tenant_id, NEW.account_id, 'content', NEW.external_id);
    end if;
    if NEW.body <> '' and exists (
        select 1 from conv_network_deletions d
        where d.tenant_id = NEW.tenant_id
          and d.account_id = NEW.account_id
          and d.external_id = NEW.external_id
          and d.lifted_at is null
          and d.subject = 'content'
    ) then
        raise exception 'active tombstone refuses text';
    end if;
    return NEW;
end;
$$;

create trigger line_notes_no_tombstone_text
    before insert or update on line_notes
    for each row execute function kazmax_line_refuse_tombstone_text();

-- The vault reference is a uuid, never the token.
create table line_accounts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    access_token_ref uuid not null,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade,
    unique (tenant_id, account_id)
);
alter table line_accounts enable row level security;
alter table line_accounts force row level security;
create policy line_accounts_tenant on line_accounts
    using (tenant_id = current_setting('kazmax.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
