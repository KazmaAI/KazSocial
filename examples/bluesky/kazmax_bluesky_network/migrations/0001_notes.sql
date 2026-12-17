-- Notes this network stores. A deletion on the network clears the text.
-- The trigger listens for kind and lifted_at. lifted_at alone is not enough:
-- a statement that only sets kind would not fire it.

create table bluesky_notes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    body text not null default '',
    cleared_at timestamptz,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, id)
);
alter table bluesky_notes enable row level security;
alter table bluesky_notes force row level security;
create policy bluesky_notes_tenant on bluesky_notes
    using (tenant_id = current_setting('kazmax.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

insert into conv_private_kinds (id, kind)
    values ('00000000-0000-7000-8000-00000000b510', 'bluesky.direct_message');

create function kazmax_bluesky_on_network_deletion()
    returns trigger
    language plpgsql
    as $$
begin
    -- A lift is not a new deletion. When lifted_at is set, keep the tombstone
    -- and do not write the text back. A statement that sets kind alone still
    -- reaches the clear below, because this trigger listens for kind too.
    if NEW.lifted_at is not null then
        return NEW;
    end if;
    update bluesky_notes
        set body = '', cleared_at = now()
        where tenant_id = NEW.tenant_id and account_id = NEW.account_id;
    return NEW;
end;
$$;

create trigger bluesky_network_deletions
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazmax_bluesky_on_network_deletion();
