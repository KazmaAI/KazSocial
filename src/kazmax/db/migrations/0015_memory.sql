-- 0015_memory: Memory: the audience (keyed by X user id), episodes, facts with provenance and speaker,
-- entities, vectors, summaries and the forget ledger every writer checks first.

-- X users per X account, keyed by X user id, never by handle.
create table audience_people (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    x_user_id text not null,
    pseudonym text,
    current_handle text,
    display_name text,
    language text,
    first_seen_at timestamptz not null default now(),
    last_seen_at timestamptz not null default now(),
    interactions integer not null default 0,
    restricted boolean not null default false,
    do_not_engage boolean not null default false,
    deleted_on_x_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_account_id, x_user_id),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_accounts (tenant_id, id) on delete restrict
);
create index audience_people_tenant_idx on audience_people (tenant_id, created_at);
create index audience_people_pseudonym_idx on audience_people (tenant_id, pseudonym);
create index audience_people_last_seen_at_idx on audience_people (tenant_id, last_seen_at);
create trigger audience_people_touch before update on audience_people
    for each row execute function kazmax_touch_updated_at();
alter table audience_people enable row level security;
alter table audience_people force row level security;
create policy audience_people_tenant on audience_people using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- The handle history of each person.
create table audience_handles (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    person_id uuid not null,
    handle text not null,
    handle_folded text not null,
    seen_from timestamptz not null,
    seen_to timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, person_id) references audience_people (tenant_id, id) on delete cascade
);
create index audience_handles_tenant_idx on audience_handles (tenant_id, created_at);
create index audience_handles_handle_folded_idx on audience_handles (tenant_id, handle_folded);
create trigger audience_handles_touch before update on audience_handles
    for each row execute function kazmax_touch_updated_at();
alter table audience_handles enable row level security;
alter table audience_handles force row level security;
create policy audience_handles_tenant on audience_handles using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Notes a member wrote about a person.
create table audience_notes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    person_id uuid not null,
    author_member_id uuid not null,
    body text not null,
    visibility text not null default 'workspace' check (visibility in ('workspace', 'private')),
    deleted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, person_id) references audience_people (tenant_id, id) on delete cascade,
    foreign key (tenant_id, author_member_id) references members (tenant_id, id) on delete restrict
);
create index audience_notes_tenant_idx on audience_notes (tenant_id, created_at);
create index audience_notes_person_id_idx on audience_notes (tenant_id, person_id);
create trigger audience_notes_touch before update on audience_notes
    for each row execute function kazmax_touch_updated_at();
alter table audience_notes enable row level security;
alter table audience_notes force row level security;
create policy audience_notes_tenant on audience_notes using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- People, organisations, places and topics.
create table memory_entities (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid,
    kind text not null check (kind in ('person', 'organisation', 'place', 'product', 'topic', 'event', 'campaign', 'case', 'other')),
    name text not null,
    name_folded text not null,
    person_id uuid,
    aliases text[] not null default '{}',
    description text,
    merged_into uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_accounts (tenant_id, id) on delete set null (x_account_id),
    foreign key (tenant_id, person_id) references audience_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, merged_into) references memory_entities (tenant_id, id) on delete set null (merged_into)
);
create index memory_entities_tenant_idx on memory_entities (tenant_id, created_at);
create index memory_entities_name_folded_idx on memory_entities (tenant_id, name_folded);
create index memory_entities_person_id_idx on memory_entities (tenant_id, person_id);
create trigger memory_entities_touch before update on memory_entities
    for each row execute function kazmax_touch_updated_at();
alter table memory_entities enable row level security;
alter table memory_entities force row level security;
create policy memory_entities_tenant on memory_entities using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- What happened: one mention, reply, message or note, with its source.
create table memory_episodes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    person_id uuid,
    kind text not null check (kind in ('mention', 'reply', 'dm', 'chat', 'note', 'import')),
    source_kind text not null,
    source_id text not null,
    occurred_at timestamptz not null,
    body text,
    body_folded text,
    language text,
    speaker_kind text not null check (speaker_kind in ('audience_person', 'member', 'organisation', 'agent', 'system')),
    provenance text not null check (provenance in ('x_post', 'x_dm', 'x_chat', 'member_note', 'document', 'import', 'agent_draft')),
    summary_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_accounts (tenant_id, id) on delete restrict,
    foreign key (tenant_id, person_id) references audience_people (tenant_id, id) on delete set null (person_id)
);
create index memory_episodes_tenant_idx on memory_episodes (tenant_id, created_at);
create index memory_episodes_person_id_occurred_at_idx on memory_episodes (tenant_id, person_id, occurred_at);
create index memory_episodes_source_kind_source_id_idx on memory_episodes (tenant_id, source_kind, source_id);
create trigger memory_episodes_touch before update on memory_episodes
    for each row execute function kazmax_touch_updated_at();
alter table memory_episodes enable row level security;
alter table memory_episodes force row level security;
create policy memory_episodes_tenant on memory_episodes using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Facts with provenance, speaker and validity. A model's reading is never stored as a person's own
-- statement, outside text is never the organisation's, and sensitive traits are never inferred.
create table memory_facts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    person_id uuid,
    entity_id uuid,
    subject text not null,
    predicate text not null,
    object text not null,
    object_folded text,
    category text not null default 'general',
    language text,
    provenance text not null check (provenance in ('x_post', 'x_dm', 'x_chat', 'member_statement', 'document', 'import', 'model_inference')),
    speaker_kind text not null check (speaker_kind in ('audience_person', 'member', 'organisation', 'model', 'system')),
    speaker_ref text,
    source_episode_id uuid,
    source_ref text,
    confidence numeric(4, 3) check (confidence between 0 and 1),
    valid_from timestamptz not null default now(),
    valid_to timestamptz,
    superseded_by uuid,
    recorded_by text check (recorded_by in ('extractor_deep', 'extractor_quick', 'member', 'import')),
    restricted boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check (valid_to is null or valid_to >= valid_from),
    check (provenance <> 'model_inference' or speaker_kind = 'model'),
    check (speaker_kind <> 'audience_person' or provenance in ('x_post', 'x_dm', 'x_chat')),
    check (speaker_kind not in ('organisation', 'member') or provenance in ('member_statement', 'document', 'import')),
    check (not (provenance = 'model_inference' and category in ('health', 'religion', 'politics', 'ethnicity', 'sexual_orientation', 'sex_life', 'trade_union', 'genetic', 'biometric', 'criminal_record', 'financial_hardship', 'immigration_status', 'children', 'disability', 'sect', 'tribe_or_lineage', 'nationality', 'gender_identity'))),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_accounts (tenant_id, id) on delete restrict,
    foreign key (tenant_id, person_id) references audience_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, entity_id) references memory_entities (tenant_id, id) on delete set null (entity_id),
    foreign key (tenant_id, source_episode_id) references memory_episodes (tenant_id, id) on delete set null (source_episode_id),
    foreign key (tenant_id, superseded_by) references memory_facts (tenant_id, id) on delete set null (superseded_by)
);
create index memory_facts_tenant_idx on memory_facts (tenant_id, created_at);
create index memory_facts_person_id_valid_to_idx on memory_facts (tenant_id, person_id, valid_to);
create index memory_facts_subject_predicate_idx on memory_facts (tenant_id, subject, predicate);
create trigger memory_facts_touch before update on memory_facts
    for each row execute function kazmax_touch_updated_at();
alter table memory_facts enable row level security;
alter table memory_facts force row level security;
create policy memory_facts_tenant on memory_facts using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Every change of a fact; history is kept.
create table memory_fact_history (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    fact_id uuid not null,
    change text not null check (change in ('added', 'changed', 'superseded', 'retracted', 'rectified', 'restricted')),
    previous jsonb,
    changed_by_kind text not null check (changed_by_kind in ('extractor', 'member', 'dsr', 'system')),
    changed_by uuid,
    reason text,
    changed_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, fact_id) references memory_facts (tenant_id, id) on delete cascade,
    foreign key (tenant_id, changed_by) references members (tenant_id, id) on delete set null (changed_by)
);
create index memory_fact_history_tenant_idx on memory_fact_history (tenant_id, created_at);
create index memory_fact_history_fact_id_changed_at_idx on memory_fact_history (tenant_id, fact_id, changed_at);
create trigger memory_fact_history_touch before update on memory_fact_history
    for each row execute function kazmax_touch_updated_at();
alter table memory_fact_history enable row level security;
alter table memory_fact_history force row level security;
create policy memory_fact_history_tenant on memory_fact_history using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Relations between entities.
create table memory_entity_links (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    from_entity_id uuid not null,
    to_entity_id uuid not null,
    relation text not null,
    confidence numeric(4, 3) check (confidence between 0 and 1),
    provenance text not null,
    source_episode_id uuid,
    valid_from timestamptz,
    valid_to timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, from_entity_id, to_entity_id, relation),
    unique (tenant_id, id),
    foreign key (tenant_id, from_entity_id) references memory_entities (tenant_id, id) on delete cascade,
    foreign key (tenant_id, to_entity_id) references memory_entities (tenant_id, id) on delete cascade,
    foreign key (tenant_id, source_episode_id) references memory_episodes (tenant_id, id) on delete set null (source_episode_id)
);
create index memory_entity_links_tenant_idx on memory_entity_links (tenant_id, created_at);
create trigger memory_entity_links_touch before update on memory_entity_links
    for each row execute function kazmax_touch_updated_at();
alter table memory_entity_links enable row level security;
alter table memory_entity_links force row level security;
create policy memory_entity_links_tenant on memory_entity_links using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Possible duplicate entities waiting for a person: people are never merged on their own.
create table memory_entity_merges (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    keep_entity_id uuid not null,
    merge_entity_id uuid not null,
    score numeric(4, 3) not null check (score between 0 and 1),
    reason text,
    status text not null default 'pending' check (status in ('pending', 'merged', 'rejected', 'expired')),
    decided_by uuid,
    decided_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, keep_entity_id, merge_entity_id),
    check (keep_entity_id <> merge_entity_id),
    unique (tenant_id, id),
    foreign key (tenant_id, keep_entity_id) references memory_entities (tenant_id, id) on delete cascade,
    foreign key (tenant_id, merge_entity_id) references memory_entities (tenant_id, id) on delete cascade,
    foreign key (tenant_id, decided_by) references members (tenant_id, id) on delete set null (decided_by)
);
create index memory_entity_merges_tenant_idx on memory_entity_merges (tenant_id, created_at);
create index memory_entity_merges_status_created_at_idx on memory_entity_merges (tenant_id, status, created_at);
create trigger memory_entity_merges_touch before update on memory_entity_merges
    for each row execute function kazmax_touch_updated_at();
alter table memory_entity_merges enable row level security;
alter table memory_entity_merges force row level security;
create policy memory_entity_merges_tenant on memory_entity_merges using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Embeddings of facts, episodes, summaries and entities (pgvector). One partial HNSW index per model and
-- dimension is added when a model is configured.
create table memory_vectors (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    owner_kind text not null check (owner_kind in ('fact', 'episode', 'summary', 'entity')),
    owner_id uuid not null,
    x_account_id uuid,
    model text not null,
    dimensions integer not null check (dimensions > 0),
    embedding vector not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, owner_kind, owner_id, model),
    check (vector_dims(embedding) = dimensions),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_accounts (tenant_id, id) on delete set null (x_account_id)
);
create index memory_vectors_tenant_idx on memory_vectors (tenant_id, created_at);
create trigger memory_vectors_touch before update on memory_vectors
    for each row execute function kazmax_touch_updated_at();
alter table memory_vectors enable row level security;
alter table memory_vectors force row level security;
create policy memory_vectors_tenant on memory_vectors using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Summaries of people, conversations and periods.
create table memory_summaries (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid,
    person_id uuid,
    kind text not null check (kind in ('person', 'conversation', 'topic', 'week', 'month')),
    period_start timestamptz,
    period_end timestamptz,
    body text not null,
    language text,
    source_count integer,
    model text,
    stale boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_accounts (tenant_id, id) on delete set null (x_account_id),
    foreign key (tenant_id, person_id) references audience_people (tenant_id, id) on delete set null (person_id)
);
create index memory_summaries_tenant_idx on memory_summaries (tenant_id, created_at);
create index memory_summaries_person_id_kind_idx on memory_summaries (tenant_id, person_id, kind);
create trigger memory_summaries_touch before update on memory_summaries
    for each row execute function kazmax_touch_updated_at();
alter table memory_summaries enable row level security;
alter table memory_summaries force row level security;
create policy memory_summaries_tenant on memory_summaries using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- What was forgotten, as keyed hashes, so no writer brings it back and the ledger keeps no copy.
create table forget_ledger (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    subject_kind text not null check (subject_kind in ('audience_person', 'member', 'x_post', 'x_user', 'fact', 'episode', 'entity', 'conversation', 'phrase')),
    subject_hash bytea not null,
    scope text not null default 'all',
    reason text not null check (reason in ('dsr', 'x_compliance', 'member_request', 'retention', 'correction', 'offboarding')),
    dsr_id uuid,
    requested_by_kind text check (requested_by_kind in ('member', 'service_account', 'api_key', 'system')),
    requested_by uuid,
    applied_at timestamptz,
    receipt_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, subject_kind, subject_hash, scope),
    unique (tenant_id, id),
    foreign key (tenant_id, requested_by) references members (tenant_id, id) on delete set null (requested_by)
);
create index forget_ledger_tenant_idx on forget_ledger (tenant_id, created_at);
create trigger forget_ledger_touch before update on forget_ledger
    for each row execute function kazmax_touch_updated_at();
alter table forget_ledger enable row level security;
alter table forget_ledger force row level security;
create policy forget_ledger_tenant on forget_ledger using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
