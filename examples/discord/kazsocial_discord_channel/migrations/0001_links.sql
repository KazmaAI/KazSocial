-- Staff linking for the Discord channel. A staff channel is not a public
-- network: no interaction kind, no private kind, no deletion trigger.

create table discord_link_codes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    code_hash text not null,
    discord_user_id text not null,
    redeemed_at timestamptz,
    created_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, code_hash)
);
alter table discord_link_codes enable row level security;
alter table discord_link_codes force row level security;
create policy discord_link_codes_tenant on discord_link_codes
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create table discord_links (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    discord_user_id text not null,
    member_ref text not null,
    linked_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, discord_user_id)
);
alter table discord_links enable row level security;
alter table discord_links force row level security;
create policy discord_links_tenant on discord_links
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
