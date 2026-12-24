-- What Messenger alone stores about one connected account.
-- The Page id is conv_accounts.external_id.
-- Tokens stay in the vault.
create table messenger_account_details (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    network text not null default 'messenger.network' check (network = 'messenger.network'),
    connected_by uuid,
    disconnected_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, id, network) references conv_accounts (tenant_id, id, network) on delete cascade,
    foreign key (tenant_id, connected_by) references members (tenant_id, id) on delete set null (connected_by)
);
create index messenger_account_details_tenant_idx on messenger_account_details (tenant_id, created_at);
create trigger messenger_account_details_touch before update on messenger_account_details
    for each row execute function kazsocial_touch_updated_at();
alter table messenger_account_details enable row level security;
alter table messenger_account_details force row level security;
create policy messenger_account_details_tenant on messenger_account_details using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Private interaction kinds of this network. A public kind is not inserted.
insert into conv_private_kinds (id, kind)
    values
        ('00000000-0000-7000-8000-0000000000d4', 'messenger.message');

-- This module stores no content copy. The trigger handles the event and
-- does not write text back. Conversations clears the shared rows.
create function kazsocial_messenger_on_network_deletion()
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

create trigger conv_network_deletions_messenger
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_messenger_on_network_deletion();
