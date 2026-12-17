-- One row of staff chat. There is no interaction, no private kind and no
-- deletion trigger: a staff channel is not a public network.

create table place_chats (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    body text not null default '',
    unique (tenant_id, id)
);
alter table place_chats enable row level security;
alter table place_chats force row level security;
create policy place_chats_tenant on place_chats
    using (tenant_id = current_setting('kazmax.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
