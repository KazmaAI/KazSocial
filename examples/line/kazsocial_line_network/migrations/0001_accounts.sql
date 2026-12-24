-- The module stores no message of its own. A person's words stay in the core's
-- tables, which clear them on an unsend, on expiry and on opt-out.

insert into conv_private_kinds (id, kind)
    values ('debf0bf1-1cdb-4a7b-80a2-baba5345bfc3', 'line.message');

-- The vault reference of one account's channel access token. A uuid, never the token.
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
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
