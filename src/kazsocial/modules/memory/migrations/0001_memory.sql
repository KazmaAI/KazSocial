-- 0001_memory: Memory: staff notes, episodes, facts with provenance and speaker, entities, vectors,
-- summaries and the forget ledger every writer checks first. The people themselves are the
-- conversations module's conv_people, keyed by the network's own user id.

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
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete cascade,
    foreign key (tenant_id, author_member_id) references members (tenant_id, id) on delete restrict
);
create index audience_notes_tenant_idx on audience_notes (tenant_id, created_at);
create index audience_notes_person_id_idx on audience_notes (tenant_id, person_id);
create trigger audience_notes_touch before update on audience_notes
    for each row execute function kazsocial_touch_updated_at();
alter table audience_notes enable row level security;
alter table audience_notes force row level security;
create policy audience_notes_tenant on audience_notes using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- People, organisations, places and topics.
create table memory_entities (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid,
    kind text not null check (kind in ('person', 'organisation', 'product', 'place', 'topic', 'campaign', 'case', 'event', 'other')),
    name text not null,
    name_folded text not null,
    person_id uuid,
    aliases text[] not null default '{}',
    description text,
    merged_into uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, merged_into) references memory_entities (tenant_id, id) on delete set null (merged_into)
);
create index memory_entities_tenant_idx on memory_entities (tenant_id, created_at);
create index memory_entities_name_folded_idx on memory_entities (tenant_id, name_folded);
create index memory_entities_person_id_idx on memory_entities (tenant_id, person_id);
create trigger memory_entities_touch before update on memory_entities
    for each row execute function kazsocial_touch_updated_at();
alter table memory_entities enable row level security;
alter table memory_entities force row level security;
create policy memory_entities_tenant on memory_entities using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- What happened: one mention, reply, message or note, with its source.
create table memory_episodes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    person_id uuid,
    kind text not null check (kind in ('mention', 'reply_to_us', 'our_reply', 'quote', 'dm_in', 'dm_out', 'escalation', 'ticket', 'note', 'import')),
    source_kind text not null,
    source_id text,
    conversation_id uuid,
    occurred_at timestamptz not null,
    body text,
    body_folded text,
    language text,
    speaker_kind text not null check (speaker_kind in ('the_person', 'another_person', 'the_organisation', 'a_member', 'the_model', 'unknown')),
    provenance text not null check (provenance in ('network_post', 'network_reply', 'network_mention', 'network_quote', 'private_message', 'network_profile', 'org_post', 'member_note', 'ticket', 'crm', 'import', 'document', 'model_reading')),
    summary_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete restrict,
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, conversation_id) references conv_threads (tenant_id, id) on delete set null (conversation_id)
);
create index memory_episodes_tenant_idx on memory_episodes (tenant_id, created_at);
create index memory_episodes_person_id_occurred_at_idx on memory_episodes (tenant_id, person_id, occurred_at);
create index memory_episodes_source_kind_source_id_idx on memory_episodes (tenant_id, source_kind, source_id);
create trigger memory_episodes_touch before update on memory_episodes
    for each row execute function kazsocial_touch_updated_at();
alter table memory_episodes enable row level security;
alter table memory_episodes force row level security;
create policy memory_episodes_tenant on memory_episodes using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Facts with provenance, speaker and validity. A model's reading is never stored as a person's own
-- statement, outside text is never the organisation's, and sensitive traits are never inferred.
-- A like or dislike (polarity) is kept only as the person said it: never inferred, never about a
-- sensitive trait.
create table memory_facts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    person_id uuid,
    entity_id uuid,
    subject text not null,
    predicate text not null,
    object text not null,
    object_folded text,
    topic text not null default 'other' check (topic in ('name', 'preferred_language', 'relationship', 'product_or_service', 'case', 'preference', 'contact_preference', 'organisation', 'location', 'other')),
    category text not null default 'general',
    polarity text check (polarity in ('likes', 'dislikes', 'neutral')),
    status text not null default 'current' check (status in ('current', 'superseded', 'ended', 'disputed', 'forgotten')),
    quote text not null default '',
    language text,
    provenance text not null check (provenance in ('network_post', 'network_reply', 'network_mention', 'network_quote', 'private_message', 'network_profile', 'org_post', 'member_note', 'ticket', 'crm', 'import', 'document', 'model_reading')),
    speaker_kind text not null check (speaker_kind in ('the_person', 'another_person', 'the_organisation', 'a_member', 'the_model', 'unknown')),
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
    check (provenance <> 'model_reading' or speaker_kind = 'the_model'),
    check (speaker_kind <> 'the_person' or provenance in ('network_post', 'network_reply', 'network_mention', 'network_quote', 'private_message', 'network_profile')),
    check (speaker_kind not in ('the_organisation', 'a_member') or provenance in ('org_post', 'member_note', 'document', 'import', 'ticket', 'crm')),
    check (polarity is null or (speaker_kind = 'the_person' and provenance in ('network_post', 'network_reply', 'network_mention', 'network_quote', 'private_message', 'network_profile') and category = 'general')),
    check (not (provenance = 'model_reading' and category in ('health', 'religion', 'politics', 'ethnicity', 'sexual_orientation', 'sex_life', 'trade_union', 'genetic', 'biometric', 'criminal_record', 'financial_hardship', 'immigration_status', 'children', 'disability', 'sect', 'tribe_or_lineage', 'nationality', 'gender_identity'))),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete restrict,
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, entity_id) references memory_entities (tenant_id, id) on delete set null (entity_id),
    foreign key (tenant_id, source_episode_id) references memory_episodes (tenant_id, id) on delete set null (source_episode_id),
    foreign key (tenant_id, superseded_by) references memory_facts (tenant_id, id) on delete set null (superseded_by)
);
create index memory_facts_tenant_idx on memory_facts (tenant_id, created_at);
create index memory_facts_person_id_valid_to_idx on memory_facts (tenant_id, person_id, valid_to);
create index memory_facts_subject_predicate_idx on memory_facts (tenant_id, subject, predicate);
create trigger memory_facts_touch before update on memory_facts
    for each row execute function kazsocial_touch_updated_at();
alter table memory_facts enable row level security;
alter table memory_facts force row level security;
create policy memory_facts_tenant on memory_facts using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Every change of a fact; history is kept.
create table memory_fact_history (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    fact_id uuid not null,
    change text not null check (change in ('added', 'changed', 'superseded', 'retracted', 'rectified', 'restricted')),
    previous jsonb,
    changed_by_kind text not null check (changed_by_kind in ('extractor', 'member', 'dsr', 'system')),
    changed_by uuid,
    reason text not null check (reason in ('newer_statement', 'correction', 'ended', 'member_edit', 'merge')),
    old_value text,
    new_value text,
    new_fact_id uuid,
    changed_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, fact_id) references memory_facts (tenant_id, id) on delete cascade,
    foreign key (tenant_id, changed_by) references members (tenant_id, id) on delete set null (changed_by),
    foreign key (tenant_id, new_fact_id) references memory_facts (tenant_id, id) on delete set null (new_fact_id)
);
create index memory_fact_history_tenant_idx on memory_fact_history (tenant_id, created_at);
create index memory_fact_history_fact_id_changed_at_idx on memory_fact_history (tenant_id, fact_id, changed_at);
create trigger memory_fact_history_touch before update on memory_fact_history
    for each row execute function kazsocial_touch_updated_at();
alter table memory_fact_history enable row level security;
alter table memory_fact_history force row level security;
create policy memory_fact_history_tenant on memory_fact_history using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Relations between entities.
create table memory_entity_links (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    from_entity_id uuid not null,
    to_entity_id uuid not null,
    relation text not null,
    confidence numeric(4, 3) check (confidence between 0 and 1),
    provenance text not null check (provenance in ('network_post', 'network_reply', 'network_mention', 'network_quote', 'private_message', 'network_profile', 'org_post', 'member_note', 'ticket', 'crm', 'import', 'document', 'model_reading')),
    source_episode_id uuid,
    source_ref text,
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
    for each row execute function kazsocial_touch_updated_at();
alter table memory_entity_links enable row level security;
alter table memory_entity_links force row level security;
create policy memory_entity_links_tenant on memory_entity_links using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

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
    for each row execute function kazsocial_touch_updated_at();
alter table memory_entity_merges enable row level security;
alter table memory_entity_merges force row level security;
create policy memory_entity_merges_tenant on memory_entity_merges using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Embeddings of facts, episodes, summaries and entities (pgvector). One partial HNSW index per model and
-- dimension is added when a model is configured.
create table memory_vectors (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    owner_kind text not null check (owner_kind in ('fact', 'episode', 'summary', 'note', 'entity')),
    owner_id uuid not null,
    account_id uuid,
    person_id uuid,
    body text not null,
    body_folded text not null,
    language text,
    said_at timestamptz,
    model text not null,
    dimensions integer not null check (dimensions > 0),
    embedding vector not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, owner_kind, owner_id, model),
    check (vector_dims(embedding) = dimensions),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete cascade
);
create index memory_vectors_tenant_idx on memory_vectors (tenant_id, created_at);
create trigger memory_vectors_touch before update on memory_vectors
    for each row execute function kazsocial_touch_updated_at();
alter table memory_vectors enable row level security;
alter table memory_vectors force row level security;
create policy memory_vectors_tenant on memory_vectors using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Summaries of people, conversations and periods.
create table memory_summaries (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid,
    person_id uuid,
    kind text not null check (kind in ('person', 'conversation', 'topic', 'week', 'month')),
    period_start timestamptz,
    period_end timestamptz,
    body text not null,
    language text,
    source_count integer,
    version integer not null default 1,
    model text,
    stale boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id)
);
create index memory_summaries_tenant_idx on memory_summaries (tenant_id, created_at);
create index memory_summaries_person_id_kind_idx on memory_summaries (tenant_id, person_id, kind);
create trigger memory_summaries_touch before update on memory_summaries
    for each row execute function kazsocial_touch_updated_at();
alter table memory_summaries enable row level security;
alter table memory_summaries force row level security;
create policy memory_summaries_tenant on memory_summaries using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- What was forgotten, as keyed hashes, so no writer brings it back and the ledger keeps no copy.
-- person_id has no foreign key: the ledger outlives the person it forgets.
create table forget_ledger (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    subject_kind text not null check (subject_kind in ('audience_person', 'member', 'network_post', 'network_person', 'fact', 'episode', 'entity', 'conversation', 'phrase')),
    seq bigint generated always as identity,
    subject_hash bytea not null,
    keys bytea[] not null default '{}',
    forms text[] not null default '{}',
    scope text not null check (scope in ('person', 'fact', 'text', 'episode', 'note', 'network_content', 'network_person', 'entity')),
    person_id uuid,
    reason text not null check (reason in ('person_request', 'member_request', 'network_deletion', 'network_compliance', 'retention', 'legal_order', 'sensitive_data', 'quality', 'correction', 'offboarding')),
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
    for each row execute function kazsocial_touch_updated_at();
alter table forget_ledger enable row level security;
alter table forget_ledger force row level security;
create policy forget_ledger_tenant on forget_ledger using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- A fact that also cites another source is kept. Deleting the episode
-- clears only source_episode_id. Its vectors stay.
-- A summary is not one post. Summaries of the affected person, and summaries
-- of this account with no person, are marked stale and their body cleared
-- so deleted text is not kept inside them. Other people's summaries stay.
create function kazsocial_memory_on_network_deletion()
    returns trigger
    language plpgsql
    as $$
declare
    episodes uuid[];
    facts uuid[];
    people uuid[];
    person uuid;
begin
    if TG_OP = 'UPDATE' and (NEW.lifted_at is not null or OLD.lifted_at is null) then
        return NEW;
    end if;
    if NEW.subject = 'content' then
        select coalesce(array_agg(id), '{}'),
               coalesce(array_agg(person_id) filter (where person_id is not null), '{}')
            into episodes, people
            from memory_episodes
            where tenant_id = NEW.tenant_id
              and account_id = NEW.account_id
              and source_id = NEW.external_id;
        select coalesce(array_agg(id), '{}') into facts
            from memory_facts
            where tenant_id = NEW.tenant_id
              and account_id = NEW.account_id
              and (
                  source_ref = NEW.external_id
                  or (
                      source_episode_id = any (episodes)
                      and (source_ref is null or source_ref = ''
                           or source_ref = NEW.external_id)
                  )
              );
    elsif NEW.subject = 'person' then
        person := kazsocial_person_by_external(
            NEW.tenant_id, NEW.account_id, NEW.external_id);
        people := case when person is null then '{}' else array[person] end;
        select coalesce(array_agg(id), '{}') into episodes
            from memory_episodes
            where tenant_id = NEW.tenant_id
              and account_id = NEW.account_id
              and (source_id = NEW.external_id
                   or (person is not null and person_id = person));
        select coalesce(array_agg(id), '{}') into facts
            from memory_facts
            where tenant_id = NEW.tenant_id
              and account_id = NEW.account_id
              and (source_ref = NEW.external_id
                   or source_episode_id = any (episodes)
                   or (person is not null and person_id = person));
    else
        return NEW;
    end if;
    delete from memory_vectors
        where tenant_id = NEW.tenant_id
          and (
              (owner_kind = 'episode' and owner_id = any (episodes))
              or (owner_kind = 'fact' and owner_id = any (facts))
          );
    delete from memory_facts where tenant_id = NEW.tenant_id and id = any (facts);
    delete from memory_episodes where tenant_id = NEW.tenant_id and id = any (episodes);
    update memory_summaries
        set stale = true, body = ''
        where tenant_id = NEW.tenant_id
          and account_id = NEW.account_id
          and (person_id is null or person_id = any (people));
    return NEW;
end;
$$;

create trigger conv_network_deletions_memory
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_memory_on_network_deletion();
