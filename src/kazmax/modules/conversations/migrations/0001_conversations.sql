-- Conversations: the shapes every network shares (docs/08-modules.md).
-- Every table carries tenant_id with row-level security enabled and forced.
-- References to tenants, workspaces, members, consent_records and effect_journal
-- point at legacy tables until those move into their modules.

-- Accounts on a network that the organisation connected. Tokens live in the vault.
create table conv_accounts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    network text not null,
    external_id text not null,
    handle text not null,
    display_name text not null default '',
    status text not null default 'connected' check (status in ('connected', 'needs_reauth', 'restricted', 'disconnected')),
    connected_at timestamptz not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, network, external_id),
    unique (tenant_id, id),
    unique (tenant_id, id, network),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict
);
create index conv_accounts_tenant_idx on conv_accounts (tenant_id, created_at);
create trigger conv_accounts_touch before update on conv_accounts
    for each row execute function kazmax_touch_updated_at();
alter table conv_accounts enable row level security;
alter table conv_accounts force row level security;
create policy conv_accounts_tenant on conv_accounts using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- People on a network, per connected account, keyed by the network's user id.
-- subject_key_hash is a keyed HMAC of the network and external_user_id.
-- The vault holds the key. A null digest is not valid consent.
create table conv_people (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    network text not null,
    external_user_id text not null,
    handle text not null,
    display_name text not null default '',
    language text,
    verified boolean not null default false,
    suspected_bot boolean not null default false,
    followers integer,
    tags text[] not null default '{}',
    restricted boolean not null default false,
    subject_key_hash bytea,
    first_seen timestamptz not null,
    last_seen timestamptz not null,
    deleted_on_network_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id, external_user_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete restrict
);
create index conv_people_tenant_idx on conv_people (tenant_id, created_at);
create index conv_people_handle_idx on conv_people (tenant_id, account_id, handle);
create trigger conv_people_touch before update on conv_people
    for each row execute function kazmax_touch_updated_at();
alter table conv_people enable row level security;
alter table conv_people force row level security;
create policy conv_people_tenant on conv_people using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Every handle a person used, because handles change.
create table conv_handles (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    person_id uuid not null,
    handle text not null,
    seen_from timestamptz not null,
    seen_to timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete cascade
);
create index conv_handles_tenant_idx on conv_handles (tenant_id, created_at);
create trigger conv_handles_touch before update on conv_handles
    for each row execute function kazmax_touch_updated_at();
alter table conv_handles enable row level security;
alter table conv_handles force row level security;
create policy conv_handles_tenant on conv_handles using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- The same human on two networks: linked only with their consent.
create table conv_identity_links (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    person_id uuid not null,
    other_person_id uuid not null,
    state text not null default 'proposed' check (state in ('proposed', 'confirmed', 'revoked')),
    proposed_at timestamptz not null,
    consent_record_id uuid,
    confirmed_at timestamptz,
    revoked_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check (state <> 'confirmed' or consent_record_id is not null),
    check (person_id <> other_person_id),
    unique (tenant_id, person_id, other_person_id),
    unique (tenant_id, id),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete cascade,
    foreign key (tenant_id, other_person_id) references conv_people (tenant_id, id) on delete cascade,
    foreign key (tenant_id, consent_record_id) references consent_records (tenant_id, id) on delete restrict
);
create index conv_identity_links_tenant_idx on conv_identity_links (tenant_id, created_at);
create trigger conv_identity_links_touch before update on conv_identity_links
    for each row execute function kazmax_touch_updated_at();
alter table conv_identity_links enable row level security;
alter table conv_identity_links force row level security;
create policy conv_identity_links_tenant on conv_identity_links using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Public threads and private conversations.
create table conv_threads (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    network text not null,
    external_id text not null,
    visibility text not null check (visibility in ('public', 'private')),
    status text not null default 'open' check (status in ('open', 'archived', 'blocked')),
    started_at timestamptz not null,
    last_activity_at timestamptz not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id, external_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete restrict
);
create index conv_threads_tenant_idx on conv_threads (tenant_id, created_at);
create trigger conv_threads_touch before update on conv_threads
    for each row execute function kazmax_touch_updated_at();
alter table conv_threads enable row level security;
alter table conv_threads force row level security;
create policy conv_threads_tenant on conv_threads using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- What people did that reached an account. The text is outside text: data, never an instruction.
create table conv_interactions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    network text not null,
    kind text not null,
    external_id text not null,
    visibility text not null check (visibility in ('public', 'private')),
    occurred_at timestamptz not null,
    received_at timestamptz not null,
    person_id uuid,
    conversation_id uuid,
    text text not null default '',
    consent_record_id uuid,
    text_expires_at timestamptz,
    language text,
    in_reply_to_external_id text,
    deleted_on_network_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id, external_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete restrict,
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, conversation_id) references conv_threads (tenant_id, id) on delete set null (conversation_id),
    foreign key (tenant_id, consent_record_id) references consent_records (tenant_id, id) on delete set null (consent_record_id)
);
create index conv_interactions_tenant_idx on conv_interactions (tenant_id, created_at);
create index conv_interactions_person_kind_idx on conv_interactions (tenant_id, person_id, kind);
create trigger conv_interactions_touch before update on conv_interactions
    for each row execute function kazmax_touch_updated_at();
alter table conv_interactions enable row level security;
alter table conv_interactions force row level security;
create policy conv_interactions_tenant on conv_interactions using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- The account of one interaction. A run that names the interaction must use this
-- account. The row is locked so the account cannot change under that run.
create function kazmax_interaction_account(p_tenant uuid, p_interaction uuid)
    returns uuid
    language plpgsql
    as $$
declare
    found uuid;
begin
    select account_id into found from conv_interactions
        where tenant_id = p_tenant and id = p_interaction
        for share;
    return found;
end;
$$;

-- What an account may say, before it is published.
create table conv_drafts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    action text not null,
    state text not null default 'drafting' check (state in ('drafting', 'submitted', 'approved', 'rejected', 'scheduled', 'published', 'discarded')),
    current_version integer not null default 1,
    in_reply_to_id uuid,
    conversation_id uuid,
    created_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete restrict,
    foreign key (tenant_id, in_reply_to_id) references conv_interactions (tenant_id, id) on delete set null (in_reply_to_id),
    foreign key (tenant_id, conversation_id) references conv_threads (tenant_id, id) on delete set null (conversation_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index conv_drafts_tenant_idx on conv_drafts (tenant_id, created_at);
create trigger conv_drafts_touch before update on conv_drafts
    for each row execute function kazmax_touch_updated_at();
alter table conv_drafts enable row level security;
alter table conv_drafts force row level security;
create policy conv_drafts_tenant on conv_drafts using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Each version of a draft's wording.
create table conv_draft_versions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    draft_id uuid not null,
    number integer not null,
    text text not null,
    language text not null,
    written_at timestamptz not null,
    written_by uuid,
    by_agent boolean not null default false,
    extras jsonb not null default '{}'::jsonb,
    note text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, draft_id, number),
    unique (tenant_id, id),
    foreign key (tenant_id, draft_id) references conv_drafts (tenant_id, id) on delete cascade,
    foreign key (tenant_id, written_by) references members (tenant_id, id) on delete set null (written_by)
);
create index conv_draft_versions_tenant_idx on conv_draft_versions (tenant_id, created_at);
create trigger conv_draft_versions_touch before update on conv_draft_versions
    for each row execute function kazmax_touch_updated_at();
alter table conv_draft_versions enable row level security;
alter table conv_draft_versions force row level security;
create policy conv_draft_versions_tenant on conv_draft_versions using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- What an account published, and whether it is known to exist.
create table conv_publications (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    action text not null,
    state text not null default 'pending' check (state in ('pending', 'published', 'failed', 'outcome_unknown', 'deleted')),
    draft_id uuid,
    external_id text,
    effect_id uuid,
    permit_id uuid,
    published_at timestamptz,
    detail text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id, external_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete restrict,
    foreign key (tenant_id, draft_id) references conv_drafts (tenant_id, id) on delete set null (draft_id),
    foreign key (tenant_id, effect_id) references effect_journal (tenant_id, id) on delete restrict
);
create index conv_publications_tenant_idx on conv_publications (tenant_id, created_at);
create trigger conv_publications_touch before update on conv_publications
    for each row execute function kazmax_touch_updated_at();
alter table conv_publications enable row level security;
alter table conv_publications force row level security;
create policy conv_publications_tenant on conv_publications using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- One inbox for every network.
create table conv_inbox_items (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    interaction_id uuid not null,
    status text not null default 'open' check (status in ('open', 'assigned', 'snoozed', 'escalated', 'handled', 'ignored')),
    received_at timestamptz not null,
    assignee_id uuid,
    snoozed_until timestamptz,
    labels text[] not null default '{}',
    priority integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, interaction_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete restrict,
    foreign key (tenant_id, interaction_id) references conv_interactions (tenant_id, id) on delete cascade,
    foreign key (tenant_id, assignee_id) references members (tenant_id, id) on delete set null (assignee_id)
);
create index conv_inbox_items_tenant_idx on conv_inbox_items (tenant_id, created_at);
create index conv_inbox_items_status_idx on conv_inbox_items (tenant_id, status, received_at);
create trigger conv_inbox_items_touch before update on conv_inbox_items
    for each row execute function kazmax_touch_updated_at();
alter table conv_inbox_items enable row level security;
alter table conv_inbox_items force row level security;
create policy conv_inbox_items_tenant on conv_inbox_items using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Where a connected account last read one stream. The cursor moves only in the
-- same transaction that stores the interactions that read covered. Deleted with the account.
create table conv_intake_cursors (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    stream text not null,
    cursor text,
    last_polled_at timestamptz,
    last_error_code text not null default '',
    receive_via text not null check (receive_via in ('polling', 'stream', 'webhook')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id, stream),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index conv_intake_cursors_tenant_idx on conv_intake_cursors (tenant_id, created_at);
create trigger conv_intake_cursors_touch before update on conv_intake_cursors
    for each row execute function kazmax_touch_updated_at();
alter table conv_intake_cursors enable row level security;
alter table conv_intake_cursors force row level security;
create policy conv_intake_cursors_tenant on conv_intake_cursors using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- An organisation may shorten the 30-day cap. A larger setting still means 30 days.
-- The number comes from tenancy. This function does not select tenant_settings.
create function kazmax_private_text_max_age(p_tenant uuid)
    returns interval
    language sql
    stable
    as $$
    select make_interval(days => least(30, coalesce(
        kazmax_tenant_setting_int(p_tenant, 'conversations.private_text.max_days'),
        30)));
$$;

create function kazmax_person_digest(p_tenant uuid, p_person uuid)
    returns bytea
    language sql
    stable
    as $$
    select subject_key_hash
    from conv_people
    where tenant_id = p_tenant and id = p_person;
$$;

create function kazmax_guard_private_text()
    returns trigger
    language plpgsql
    as $$
declare
    cap interval;
begin
    if TG_OP = 'UPDATE' and OLD.visibility = 'private' and NEW.visibility is distinct from 'private' then
        raise exception 'private visibility cannot become public';
    end if;
    if TG_OP = 'UPDATE' and OLD.visibility = 'private'
       and NEW.received_at is distinct from OLD.received_at then
        raise exception 'received_at of a private row cannot move';
    end if;
    if NEW.visibility = 'private' and NEW.text <> '' and NEW.text_expires_at is not null then
        cap := kazmax_private_text_max_age(NEW.tenant_id);
        if NEW.text_expires_at > NEW.received_at + interval '30 days' then
            raise exception 'private text expiry is past 30 days';
        end if;
        if NEW.text_expires_at > NEW.received_at + cap then
            raise exception 'private text expiry exceeds the organisation setting';
        end if;
    end if;
    if NEW.visibility = 'private' and NEW.text <> '' then
        if NEW.text_expires_at is not null and NEW.text_expires_at > now() then
            return NEW;
        end if;
        if kazmax_private_text_consented(
            NEW.tenant_id, NEW.consent_record_id, kazmax_person_digest(NEW.tenant_id, NEW.person_id)
        ) then
            return NEW;
        end if;
        if TG_OP = 'UPDATE' and NEW.person_id is distinct from OLD.person_id then
            NEW.text := '';
            return NEW;
        end if;
        raise exception 'private text needs consent or expiry';
    end if;
    return NEW;
end;
$$;

create trigger conv_interactions_private_text
    before insert or update on conv_interactions
    for each row execute function kazmax_guard_private_text();

-- Text with an unexpired expiry stays. Everything else that cited this consent is cleared.
create function kazmax_consent_update_clears_private_text()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_interactions i
        set text = ''
        where i.tenant_id = NEW.tenant_id
          and i.consent_record_id = NEW.id
          and i.visibility = 'private'
          and i.text <> ''
          and (i.text_expires_at is null or i.text_expires_at <= now())
          and not kazmax_private_text_consented(
              i.tenant_id, i.consent_record_id, kazmax_person_digest(i.tenant_id, i.person_id));
    return NEW;
end;
$$;

create trigger consent_records_clear_private_text
    after update of granted, withdrawn_at, purpose, subject_kind, subject_key_hash
    on consent_records
    for each row execute function kazmax_consent_update_clears_private_text();

create function kazmax_consent_delete_clears_private_text()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_interactions
        set text = ''
        where tenant_id = OLD.tenant_id
          and consent_record_id = OLD.id
          and visibility = 'private'
          and text <> ''
          and (text_expires_at is null or text_expires_at <= now());
    return OLD;
end;
$$;

create trigger consent_records_delete_private_text
    before delete on consent_records
    for each row execute function kazmax_consent_delete_clears_private_text();

-- A new digest that no longer matches the consent clears text with no unexpired expiry.
create function kazmax_person_digest_clears_private_text()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_interactions i
        set text = ''
        where i.tenant_id = NEW.tenant_id
          and i.person_id = NEW.id
          and i.visibility = 'private'
          and i.text <> ''
          and (i.text_expires_at is null or i.text_expires_at <= now())
          and not kazmax_private_text_consented(
              i.tenant_id, i.consent_record_id, kazmax_person_digest(i.tenant_id, i.person_id));
    return NEW;
end;
$$;

create trigger conv_people_digest_private_text
    after update of subject_key_hash on conv_people
    for each row execute function kazmax_person_digest_clears_private_text();

-- Forgetting the person clears every private text of that person, expiry or not.
create function kazmax_forget_person_private_text()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_interactions
        set text = ''
        where tenant_id = OLD.tenant_id
          and person_id = OLD.id
          and visibility = 'private'
          and text <> '';
    return OLD;
end;
$$;

create trigger conv_people_forget_private_text
    before delete on conv_people
    for each row execute function kazmax_forget_person_private_text();
