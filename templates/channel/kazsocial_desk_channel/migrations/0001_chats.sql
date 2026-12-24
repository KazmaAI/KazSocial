-- One row of staff chat. There is no interaction, no private kind and no
-- deletion trigger: a staff channel is not a public network.

create table desk_chats (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    body text not null default '',
    unique (tenant_id, id)
);
alter table desk_chats enable row level security;
alter table desk_chats force row level security;
create policy desk_chats_tenant on desk_chats
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
