-- The vault reference of each account's credentials. No column keeps a
-- person's words, so there is no deletion trigger.
create table matrix_tokens (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    token_ref uuid not null,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, id),
    unique (tenant_id, account_id)
);
alter table matrix_tokens enable row level security;
alter table matrix_tokens force row level security;
create policy matrix_tokens_tenant on matrix_tokens
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

insert into conv_private_kinds (id, kind)
    values ('3c25aaa3-7493-497b-abc4-5bd98f2ea75b', 'matrix.private_note');
