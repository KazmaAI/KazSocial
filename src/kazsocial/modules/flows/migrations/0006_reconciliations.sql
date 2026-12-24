-- 0006_reconciliations: how often an unsettled send has been asked about.
--
-- One row for one journalled send of this module. attempts and next_at make
-- the asking bounded and ever slower. ended_at is set when the bound is
-- reached and a person must look. Nothing here ever sends.

create table flow_reconciliations (
    id uuid primary key default gen_random_uuid(),
    tenant_id uuid not null references tenants (id),
    effect_id uuid not null,
    account_id uuid not null,
    attempts integer not null default 0,
    next_at timestamptz not null default now(),
    ended_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create unique index flow_reconciliations_effect_idx on flow_reconciliations (tenant_id, effect_id);
create trigger flow_reconciliations_touch before update on flow_reconciliations
    for each row execute function kazsocial_touch_updated_at();
alter table flow_reconciliations enable row level security;
alter table flow_reconciliations force row level security;
create policy flow_reconciliations_tenant on flow_reconciliations using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
