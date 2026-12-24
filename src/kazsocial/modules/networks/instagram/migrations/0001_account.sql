-- What Instagram alone stores about one connected account.
-- page_id is the linked Page. Empty when there is no Page.
-- Tokens stay in the vault.
create table instagram_account_details (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    network text not null default 'instagram.network' check (network = 'instagram.network'),
    page_id text not null default '',
    connected_by uuid,
    disconnected_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, id, network) references conv_accounts (tenant_id, id, network) on delete cascade,
    foreign key (tenant_id, connected_by) references members (tenant_id, id) on delete set null (connected_by)
);
create index instagram_account_details_tenant_idx on instagram_account_details (tenant_id, created_at);
create trigger instagram_account_details_touch before update on instagram_account_details
    for each row execute function kazsocial_touch_updated_at();
alter table instagram_account_details enable row level security;
alter table instagram_account_details force row level security;
create policy instagram_account_details_tenant on instagram_account_details using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Private interaction kinds of this network. A public kind is not inserted.
insert into conv_private_kinds (id, kind)
    values
        ('00000000-0000-7000-8000-0000000000d1', 'instagram.private_message'),
        ('00000000-0000-7000-8000-0000000000d7', 'instagram.story.mention'),
        ('00000000-0000-7000-8000-0000000000d9', 'instagram.story.reply');

-- This module stores no content copy. The trigger handles the event and
-- does not write text back. Conversations clears the shared rows.
create function kazsocial_instagram_on_network_deletion()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP = 'UPDATE' and (NEW.lifted_at is not null or OLD.lifted_at is null) then
        return NEW;
    end if;
    return NEW;
end;
$$;

create trigger conv_network_deletions_instagram
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_instagram_on_network_deletion();
