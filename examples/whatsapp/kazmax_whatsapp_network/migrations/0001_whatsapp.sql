-- Token references and delivery statuses. Neither holds a person's words.

create table wacloud_tokens (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    secret_ref uuid not null,
    unique (tenant_id, account_id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
alter table wacloud_tokens enable row level security;
alter table wacloud_tokens force row level security;
create policy wacloud_tokens_tenant on wacloud_tokens
    using (tenant_id = current_setting('kazmax.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

create table wacloud_deliveries (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    status text not null check (status in ('sent', 'delivered', 'read', 'failed')),
    recorded_at timestamptz not null default now(),
    effect_id uuid,
    error_code integer,
    unique (tenant_id, account_id, external_id, status),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
alter table wacloud_deliveries enable row level security;
alter table wacloud_deliveries force row level security;
create policy wacloud_deliveries_tenant on wacloud_deliveries
    using (tenant_id = current_setting('kazmax.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

insert into conv_private_kinds (id, kind)
    values ('7ba5eada-5b3a-44c4-b4fb-cfa7ed78d298', 'wacloud.message');

-- No row here holds words. A deletion still forgets the statuses kept under that message id.
create function kazmax_wacloud_on_network_deletion()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.lifted_at is not null or NEW.subject is distinct from 'content' then
        return NEW;
    end if;
    delete from wacloud_deliveries
        where tenant_id = NEW.tenant_id
          and account_id = NEW.account_id
          and external_id = NEW.external_id;
    return NEW;
end;
$$;

create trigger wacloud_network_deletions
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazmax_wacloud_on_network_deletion();
