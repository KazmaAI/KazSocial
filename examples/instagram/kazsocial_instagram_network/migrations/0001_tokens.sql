-- One access token reference for each connected account. No content is stored.

create table igdm_tokens (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    token_ref uuid not null,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, account_id),
    unique (tenant_id, id)
);
alter table igdm_tokens enable row level security;
alter table igdm_tokens force row level security;
create policy igdm_tokens_tenant on igdm_tokens
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

insert into conv_private_kinds (id, kind)
    values ('7b1c4f02-9a3e-4d5b-8c61-2f0a9e7d4b13', 'igdm.message');
