-- 0001_scheduling: Scheduling: schedules (once, cron, RRULE, slots), posting slots and campaigns.

-- Schedules that fire jobs under their tenant.
create table schedules (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    kind text not null check (kind in ('once', 'cron', 'rrule', 'slots')),
    expression text not null default '',
    timezone text not null default 'UTC',
    calendar_id uuid,
    starts_at timestamptz not null,
    ends_at timestamptz,
    max_count integer,
    fire_count integer not null default 0,
    status text not null default 'active' check (status in ('active', 'paused', 'finished', 'cancelled')),
    target_kind text not null check (target_kind in ('post_draft', 'thread', 'campaign_item', 'report', 'job')),
    target_id uuid,
    job_kind text,
    job_payload jsonb not null default '{}',
    respect_blackouts boolean not null default true,
    skip_holidays boolean not null default false,
    skip_weekends boolean not null default false,
    next_fire_at timestamptz,
    last_fired_at timestamptz,
    claimed_until timestamptz,
    created_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, calendar_id) references calendars (tenant_id, id) on delete set null (calendar_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index schedules_tenant_idx on schedules (tenant_id, created_at);
create index schedules_status_next_fire_at_idx on schedules (tenant_id, status, next_fire_at);
create index schedules_due_idx on schedules (next_fire_at) where status = 'active';
create trigger schedules_touch before update on schedules
    for each row execute function kazsocial_touch_updated_at();
alter table schedules enable row level security;
alter table schedules force row level security;
create policy schedules_tenant on schedules using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Posting slots that drafts fill in order.
create table schedule_slots (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    schedule_id uuid not null,
    slot_at timestamptz not null,
    status text not null default 'free' check (status in ('free', 'filled', 'skipped', 'published', 'missed')),
    draft_id uuid,
    filled_at timestamptz,
    published_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, schedule_id, slot_at),
    unique (tenant_id, id),
    foreign key (tenant_id, schedule_id) references schedules (tenant_id, id) on delete cascade,
    foreign key (tenant_id, draft_id) references conv_drafts (tenant_id, id) on delete set null (draft_id)
);
create index schedule_slots_tenant_idx on schedule_slots (tenant_id, created_at);
create index schedule_slots_status_slot_at_idx on schedule_slots (tenant_id, status, slot_at);
create trigger schedule_slots_touch before update on schedule_slots
    for each row execute function kazsocial_touch_updated_at();
alter table schedule_slots enable row level security;
alter table schedule_slots force row level security;
create policy schedule_slots_tenant on schedule_slots using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Campaigns: planned series of posts.
create table campaigns (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    account_id uuid,
    name text not null,
    description text,
    status text not null default 'draft' check (status in ('draft', 'scheduled', 'running', 'paused', 'finished', 'cancelled')),
    starts_at timestamptz,
    ends_at timestamptz,
    timezone text not null default 'UTC',
    created_by uuid,
    finished_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index campaigns_tenant_idx on campaigns (tenant_id, created_at);
create index campaigns_status_idx on campaigns (tenant_id, status);
create trigger campaigns_touch before update on campaigns
    for each row execute function kazsocial_touch_updated_at();
alter table campaigns enable row level security;
alter table campaigns force row level security;
create policy campaigns_tenant on campaigns using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The posts of a campaign, in order.
create table campaign_items (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    campaign_id uuid not null,
    position integer not null check (position >= 0),
    draft_id uuid,
    schedule_slot_id uuid,
    planned_at timestamptz,
    status text not null default 'pending' check (status in ('pending', 'scheduled', 'published', 'skipped', 'failed')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, campaign_id, position),
    unique (tenant_id, id),
    foreign key (tenant_id, campaign_id) references campaigns (tenant_id, id) on delete cascade,
    foreign key (tenant_id, draft_id) references conv_drafts (tenant_id, id) on delete set null (draft_id),
    foreign key (tenant_id, schedule_slot_id) references schedule_slots (tenant_id, id) on delete set null (schedule_slot_id)
);
create index campaign_items_tenant_idx on campaign_items (tenant_id, created_at);
create trigger campaign_items_touch before update on campaign_items
    for each row execute function kazsocial_touch_updated_at();
alter table campaign_items enable row level security;
alter table campaign_items force row level security;
create policy campaign_items_tenant on campaign_items using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
