-- 0003_link_keys: the vault reference of an outside link check's key. The row is
-- the switch: with no row, no address leaves.

create table moderation_link_keys (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    service text not null check (service in ('google_web_risk')),
    api_key_ref_id uuid not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, service),
    foreign key (tenant_id, api_key_ref_id)
        references secret_refs (tenant_id, id) on delete cascade
);
create index moderation_link_keys_tenant_idx on moderation_link_keys (tenant_id, created_at);
create trigger moderation_link_keys_touch before update on moderation_link_keys
    for each row execute function kazsocial_touch_updated_at();
alter table moderation_link_keys enable row level security;
alter table moderation_link_keys force row level security;
create policy moderation_link_keys_tenant on moderation_link_keys
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
