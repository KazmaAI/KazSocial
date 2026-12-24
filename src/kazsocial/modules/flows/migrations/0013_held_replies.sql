-- 0013_held_replies: since when a reply has been held by quiet hours.
--
-- A held reply waits and is sent later. The wait has a bound, counted from the
-- first time it was held, so it must survive a restart. A hold that starts long
-- after the last one ended is a new wait.

create table flow_holds (
    id uuid primary key default gen_random_uuid(),
    tenant_id uuid not null references tenants (id),
    interaction_id uuid not null,
    held_since timestamptz not null default now(),
    held_until timestamptz not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, interaction_id),
    unique (tenant_id, id),
    foreign key (tenant_id, interaction_id)
        references conv_interactions (tenant_id, id) on delete cascade
);
create index flow_holds_interaction_idx on flow_holds (tenant_id, interaction_id);
create trigger flow_holds_touch before update on flow_holds
    for each row execute function kazsocial_touch_updated_at();
alter table flow_holds enable row level security;
alter table flow_holds force row level security;
create policy flow_holds_tenant on flow_holds using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
