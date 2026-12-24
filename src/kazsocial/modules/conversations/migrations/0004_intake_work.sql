-- Work a committed cursor must not skip. One row per stored interaction.
-- The row is inserted in the same transaction as the interaction and the cursor.
-- pending is not handed to a flow yet. claimed is held by one worker.
-- done was handed, or a rule refused it. A claim older than 60 seconds is
-- pending again, so a dead worker does not keep the work.

create table conv_intake_work (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    interaction_id uuid not null,
    status text not null check (status in ('pending', 'claimed', 'done')),
    claimed_at timestamptz,
    queued_at timestamptz not null default clock_timestamp(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, interaction_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade,
    foreign key (tenant_id, interaction_id) references conv_interactions (tenant_id, id) on delete cascade
);
create index conv_intake_work_tenant_idx on conv_intake_work (tenant_id, account_id, status, queued_at);
create trigger conv_intake_work_touch before update on conv_intake_work
    for each row execute function kazsocial_touch_updated_at();
alter table conv_intake_work enable row level security;
alter table conv_intake_work force row level security;
create policy conv_intake_work_tenant on conv_intake_work using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
