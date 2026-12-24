-- Notes this network stores. A deletion on the network clears the text.
-- The trigger listens for kind and lifted_at. lifted_at alone is not enough:
-- a statement that only sets kind would not fire it.

create table mastodon_notes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    body text not null default '',
    cleared_at timestamptz,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, id)
);
alter table mastodon_notes enable row level security;
alter table mastodon_notes force row level security;
create policy mastodon_notes_tenant on mastodon_notes
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

insert into conv_private_kinds (id, kind)
    values ('67884e58-a800-452e-a4d5-b8700813a90d', 'mastodon.direct');
insert into conv_private_kinds (id, kind)
    values ('42bf1585-6b2c-4efb-ba7c-6b3ecb110c61', 'mastodon.followers_only');

-- One identity: tenant, account, subject, external id. Lengths stop a colon
-- inside an id from matching a different identity. The note write and the
-- content tombstone both take it before they read the other row.
create function kazsocial_mastodon_content_lock(
    p_tenant uuid, p_account uuid, p_subject text, p_external text)
    returns void
    language plpgsql
    as $$
begin
    perform pg_advisory_xact_lock(hashtextextended(
        'kazsocial-content|'
        || length(p_tenant::text) || '|' || p_tenant::text || '|'
        || length(p_account::text) || '|' || p_account::text || '|'
        || length(p_subject) || '|' || p_subject || '|'
        || length(p_external) || '|' || p_external, 0));
end;
$$;

create function kazsocial_mastodon_on_network_deletion()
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
    perform kazsocial_mastodon_content_lock(
        NEW.tenant_id, NEW.account_id, NEW.subject, NEW.external_id);
    update mastodon_notes
        set body = '', cleared_at = now()
        where tenant_id = NEW.tenant_id
          and account_id = NEW.account_id
          and external_id = NEW.external_id;
    return NEW;
end;
$$;

create trigger mastodon_network_deletions
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_mastodon_on_network_deletion();

-- An active tombstone refuses text. Clearing the copy to '' is allowed.
create function kazsocial_mastodon_refuse_tombstone_text()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.body <> '' then
        perform kazsocial_mastodon_content_lock(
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

create trigger mastodon_notes_no_tombstone_text
    before insert or update on mastodon_notes
    for each row execute function kazsocial_mastodon_refuse_tombstone_text();
