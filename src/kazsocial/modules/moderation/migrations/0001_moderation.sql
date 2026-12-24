-- 0001_moderation: Moderation: policies, results, block lists and their entries.

-- What is checked, inbound and outbound.
create table moderation_policies (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    name text not null,
    stage text not null check (stage in ('outgoing_draft', 'before_publish', 'incoming', 'profile')),
    rules jsonb not null default '[]',
    account_id uuid,
    languages text[] not null default '{}',
    action_on_flag text not null default 'review' check (action_on_flag in ('block', 'review', 'warn', 'allow')),
    model_route_id uuid,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, model_route_id) references model_routes (tenant_id, id) on delete set null (model_route_id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index moderation_policies_tenant_idx on moderation_policies (tenant_id, created_at);
create trigger moderation_policies_touch before update on moderation_policies
    for each row execute function kazsocial_touch_updated_at();
alter table moderation_policies enable row level security;
alter table moderation_policies force row level security;
create policy moderation_policies_tenant on moderation_policies using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Verdicts on drafts and incoming text.
create table moderation_results (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    policy_id uuid,
    subject_type text not null check (subject_type in ('draft_version', 'network_post', 'private_message', 'chat_message', 'kb_chunk', 'note')),
    subject_id uuid not null,
    stage text not null check (stage in ('outgoing_draft', 'before_publish', 'incoming', 'profile')),
    verdict text not null check (verdict in ('allow', 'flag', 'block', 'error')),
    categories jsonb not null default '{}',
    scores jsonb,
    engine text,
    blocklist_entry_id uuid,
    reviewed_by uuid,
    reviewed_at timestamptz,
    override text check (override in ('allow', 'block')),
    override_note text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, policy_id) references moderation_policies (tenant_id, id) on delete set null (policy_id),
    foreign key (tenant_id, reviewed_by) references members (tenant_id, id) on delete set null (reviewed_by)
);
create index moderation_results_tenant_idx on moderation_results (tenant_id, created_at);
create index moderation_results_subject_type_subject_id_idx on moderation_results (tenant_id, subject_type, subject_id);
create index moderation_results_verdict_created_at_idx on moderation_results (tenant_id, verdict, created_at);
create trigger moderation_results_touch before update on moderation_results
    for each row execute function kazsocial_touch_updated_at();
alter table moderation_results enable row level security;
alter table moderation_results force row level security;
create policy moderation_results_tenant on moderation_results using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Lists of words, handles, domains or users.
create table blocklists (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    name text not null,
    kind text not null check (kind in ('words', 'handles', 'domains', 'users')),
    action text not null default 'review' check (action in ('block', 'review', 'ignore')),
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index blocklists_tenant_idx on blocklists (tenant_id, created_at);
create trigger blocklists_touch before update on blocklists
    for each row execute function kazsocial_touch_updated_at();
alter table blocklists enable row level security;
alter table blocklists force row level security;
create policy blocklists_tenant on blocklists using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Entries, folded; matched as the exact form or a whole word, never as a prefix.
create table blocklist_entries (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    blocklist_id uuid not null,
    value text not null,
    value_folded text not null,
    match_kind text not null default 'whole_word' check (match_kind in ('exact', 'whole_word')),
    language text,
    note text,
    added_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, blocklist_id, value_folded),
    unique (tenant_id, id),
    foreign key (tenant_id, blocklist_id) references blocklists (tenant_id, id) on delete cascade,
    foreign key (tenant_id, added_by) references members (tenant_id, id) on delete set null (added_by)
);
create index blocklist_entries_tenant_idx on blocklist_entries (tenant_id, created_at);
create trigger blocklist_entries_touch before update on blocklist_entries
    for each row execute function kazsocial_touch_updated_at();
alter table blocklist_entries enable row level security;
alter table blocklist_entries force row level security;
create policy blocklist_entries_tenant on blocklist_entries using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
