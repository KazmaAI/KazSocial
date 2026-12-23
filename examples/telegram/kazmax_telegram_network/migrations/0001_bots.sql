-- Which vault secret holds each bot's token. No person's words are kept here,
-- so there is no deletion trigger: the words live in conv_interactions.

create table telegram_bots (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    token_ref uuid not null,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, id),
    unique (tenant_id, account_id)
);
alter table telegram_bots enable row level security;
alter table telegram_bots force row level security;
create policy telegram_bots_tenant on telegram_bots
    using (tenant_id = current_setting('kazmax.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

insert into conv_private_kinds (id, kind)
    values ('5d396df3-55f5-4469-bd4a-63de3026838c', 'telegram.message');
