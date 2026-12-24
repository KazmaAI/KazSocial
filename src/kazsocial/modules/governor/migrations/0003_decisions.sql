-- 0003_decisions: the governor's circuits and the log of its decisions (docs/08-modules.md,
-- "Governor and flows"). A decision is kept before anything acts on it; a permit names it.

-- Who may use the agent, for each kind of use, on each connected account.
create table governor_circuits (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    use text not null check (use in ('summon', 'mention', 'private_message', 'chat')),
    mode text not null check (mode in ('open', 'allowlist', 'closed')),
    trust text not null default 'draft_only' check (trust in ('draft_only', 'ask_first', 'on_its_own')),
    allowed_person_ids uuid[] not null default '{}',
    allowed_lists text[] not null default '{}',
    allowed_tags text[] not null default '{}',
    members_allowed boolean not null default true,
    closed_response text not null default 'silence' check (closed_response in ('silence', 'polite_refusal')),
    per_person_per_day integer check (per_person_per_day > 0),
    archived boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id, use),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index governor_circuits_tenant_idx on governor_circuits (tenant_id, created_at);
create trigger governor_circuits_touch before update on governor_circuits
    for each row execute function kazsocial_touch_updated_at();
alter table governor_circuits enable row level security;
alter table governor_circuits force row level security;
create policy governor_circuits_tenant on governor_circuits using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Every answer to "may this action happen now?", in the order of the check.
create table governor_decisions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    action text not null,
    account_id uuid not null,
    outcome text not null check (outcome in ('allow', 'deny', 'ask', 'hold')),
    decided_at timestamptz not null,
    step text check (step in ('stop_all', 'network_floor', 'circuit', 'feature', 'quota', 'subject', 'moderation', 'approval')),
    reason_en text,
    reason_ar text,
    use text check (use in ('summon', 'mention', 'private_message', 'chat')),
    interaction_id uuid,
    person_id uuid,
    approval_request_id uuid,
    floor_ids text[] not null default '{}',
    draft_id uuid,
    draft_version integer,
    content_digest text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade,
    foreign key (tenant_id, interaction_id) references conv_interactions (tenant_id, id) on delete set null (interaction_id),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, approval_request_id) references approval_requests (tenant_id, id) on delete set null (approval_request_id)
);
create index governor_decisions_tenant_idx on governor_decisions (tenant_id, created_at);
create trigger governor_decisions_touch before update on governor_decisions
    for each row execute function kazsocial_touch_updated_at();
alter table governor_decisions enable row level security;
alter table governor_decisions force row level security;
create policy governor_decisions_tenant on governor_decisions using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
