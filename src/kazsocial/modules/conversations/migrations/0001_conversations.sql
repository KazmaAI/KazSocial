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
    reply_window text not null default 'unknown'
        check (reply_window in ('unknown', 'none', 'timed')),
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
    for each row execute function kazsocial_touch_updated_at();
alter table conv_accounts enable row level security;
alter table conv_accounts force row level security;
create policy conv_accounts_tenant on conv_accounts using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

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
    for each row execute function kazsocial_touch_updated_at();
alter table conv_people enable row level security;
alter table conv_people force row level security;
create policy conv_people_tenant on conv_people using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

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
    for each row execute function kazsocial_touch_updated_at();
alter table conv_handles enable row level security;
alter table conv_handles force row level security;
create policy conv_handles_tenant on conv_handles using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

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
    for each row execute function kazsocial_touch_updated_at();
alter table conv_identity_links enable row level security;
alter table conv_identity_links force row level security;
create policy conv_identity_links_tenant on conv_identity_links using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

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
    reply_window_ends_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id, external_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete restrict
);
create index conv_threads_tenant_idx on conv_threads (tenant_id, created_at);
create trigger conv_threads_touch before update on conv_threads
    for each row execute function kazsocial_touch_updated_at();
alter table conv_threads enable row level security;
alter table conv_threads force row level security;
create policy conv_threads_tenant on conv_threads using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- A template the network approved. A free-form private reply after the window uses one of these.
create table conv_message_templates (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    network text not null,
    external_id text not null,
    name text not null,
    language text not null,
    status text not null check (status in ('pending', 'approved', 'rejected')),
    approved_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id, external_id),
    unique (tenant_id, id),
    constraint conv_message_templates_approved check (
        (status = 'approved') = (approved_at is not null)),
    constraint conv_message_templates_account_network
        foreign key (tenant_id, account_id, network)
        references conv_accounts (tenant_id, id, network) on delete cascade
);
create index conv_message_templates_tenant_idx on conv_message_templates (tenant_id, created_at);
create trigger conv_message_templates_touch before update on conv_message_templates
    for each row execute function kazsocial_touch_updated_at();
alter table conv_message_templates enable row level security;
alter table conv_message_templates force row level security;
create policy conv_message_templates_tenant on conv_message_templates using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- A free-form private reply is allowed only before a timed window ends.
-- p_window_kind is the account's reply_window: 'none' (this network has no
-- window), 'timed' (a null end means no window is open), or anything else,
-- including null, which is unknown and refuses. An approved template is
-- allowed either way. The result is always true or false.
-- A send may use a template only when kazsocial_template_send_allowed says so:
-- the template belongs to that account and its status is approved.
create function kazsocial_private_send_allowed(
    p_window timestamptz, p_template_status text, p_now timestamptz,
    p_window_kind text default null)
    returns boolean
    language sql
    immutable
    as $$
    select case
        when p_template_status = 'approved' then true
        when p_window_kind = 'none' then true
        when p_window_kind = 'timed'
             and p_window is not null
             and p_now < p_window then true
        else false
    end;
$$;

create function kazsocial_template_send_allowed(
    p_tenant uuid, p_account uuid, p_template uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_message_templates
        where tenant_id = p_tenant
          and id = p_template
          and account_id = p_account
          and status = 'approved');
$$;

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
    for each row execute function kazsocial_touch_updated_at();
alter table conv_interactions enable row level security;
alter table conv_interactions force row level security;
create policy conv_interactions_tenant on conv_interactions using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The account of one interaction. A run that names the interaction must use this
-- account. The row is locked so the account cannot change under that run.
create function kazsocial_interaction_account(p_tenant uuid, p_interaction uuid)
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

-- The version a draft is on now. A channel card compares it with the version it showed.
create function kazsocial_draft_version(p_tenant uuid, p_draft uuid)
    returns integer
    language sql
    stable
    as $$
    select current_version from conv_drafts where tenant_id = p_tenant and id = p_draft;
$$;

-- The account and the author of a draft. Governor reads these instead of this table.
create function kazsocial_draft_account(p_tenant uuid, p_draft uuid)
    returns uuid
    language sql
    stable
    as $$
    select account_id from conv_drafts where tenant_id = p_tenant and id = p_draft;
$$;

create function kazsocial_draft_author(p_tenant uuid, p_draft uuid)
    returns uuid
    language sql
    stable
    as $$
    select created_by from conv_drafts where tenant_id = p_tenant and id = p_draft;
$$;
create trigger conv_drafts_touch before update on conv_drafts
    for each row execute function kazsocial_touch_updated_at();
alter table conv_drafts enable row level security;
alter table conv_drafts force row level security;
create policy conv_drafts_tenant on conv_drafts using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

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
    for each row execute function kazsocial_touch_updated_at();
alter table conv_draft_versions enable row level security;
alter table conv_draft_versions force row level security;
create policy conv_draft_versions_tenant on conv_draft_versions using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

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
    for each row execute function kazsocial_touch_updated_at();
alter table conv_publications enable row level security;
alter table conv_publications force row level security;
create policy conv_publications_tenant on conv_publications using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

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
    for each row execute function kazsocial_touch_updated_at();
alter table conv_inbox_items enable row level security;
alter table conv_inbox_items force row level security;
create policy conv_inbox_items_tenant on conv_inbox_items using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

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
    for each row execute function kazsocial_touch_updated_at();
alter table conv_intake_cursors enable row level security;
alter table conv_intake_cursors force row level security;
create policy conv_intake_cursors_tenant on conv_intake_cursors using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Kinds that carry private text. A network registers another by inserting its kind.
-- The rule does not name one kind.
create table conv_private_kinds (
    id uuid primary key,
    kind text not null unique,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create trigger conv_private_kinds_touch before update on conv_private_kinds
    for each row execute function kazsocial_touch_updated_at();
insert into conv_private_kinds (id, kind)
    values ('00000000-0000-7000-8000-0000000000c1', 'conversations.private_message');

-- An organisation may shorten the 30-day cap. A larger setting still means 30 days.
-- The number comes from tenancy. This function does not select tenant_settings.
-- The cap is measured from the earlier of received_at and now().
create function kazsocial_private_text_max_age(p_tenant uuid)
    returns interval
    language sql
    stable
    as $$
    select make_interval(days => least(30, coalesce(
        kazsocial_tenant_setting_int(p_tenant, 'conversations.private_text.max_days'),
        30)));
$$;

create function kazsocial_person_digest(p_tenant uuid, p_person uuid)
    returns bytea
    language sql
    stable
    as $$
    select subject_key_hash
    from conv_people
    where tenant_id = p_tenant and id = p_person;
$$;

-- When the person was made available again, or null when they were not.
-- Consent recorded before this time does not authorise new text.
create function kazsocial_person_returned_at(p_tenant uuid, p_person uuid)
    returns timestamptz
    language plpgsql
    stable
    as $$
declare
    found timestamptz;
begin
    if p_person is null then
        return null;
    end if;
    select max(d.lifted_at) into found
    from conv_people p
    join conv_network_deletions d
      on d.tenant_id = p.tenant_id
     and d.account_id = p.account_id
     and d.subject = 'person'
     and d.external_id = p.external_user_id
     and d.lifted_at is not null
    where p.tenant_id = p_tenant
      and p.id = p_person;
    return found;
end;
$$;

create function kazsocial_guard_private_text()
    returns trigger
    language plpgsql
    as $$
declare
    cap interval;
    base timestamptz;
    thread_visibility text;
    writing_text boolean;
    expiry_changed boolean;
    has_right boolean;
begin
    if TG_OP = 'UPDATE' and OLD.deleted_on_network_at is not null then
        NEW.deleted_on_network_at := OLD.deleted_on_network_at;
        NEW.text := '';
    end if;
    if exists (
        select 1 from conv_network_deletions d
        where d.tenant_id = NEW.tenant_id
          and d.account_id = NEW.account_id
          and d.subject = 'content'
          and d.external_id = NEW.external_id
          and d.lifted_at is null
    ) or exists (
        select 1 from conv_network_deletions d
        join conv_people p
          on p.tenant_id = d.tenant_id and p.id = NEW.person_id
        where NEW.person_id is not null
          and d.tenant_id = NEW.tenant_id
          and d.account_id = NEW.account_id
          and d.subject = 'person'
          and d.external_id = p.external_user_id
          and d.lifted_at is null
    ) then
        if NEW.deleted_on_network_at is null then
            NEW.deleted_on_network_at := now();
        end if;
    end if;
    if NEW.deleted_on_network_at is not null then
        NEW.text := '';
    end if;
    if TG_OP = 'UPDATE' and OLD.visibility = 'private' and NEW.visibility is distinct from 'private' then
        raise exception 'private visibility cannot become public';
    end if;
    if TG_OP = 'UPDATE' and OLD.visibility = 'private'
       and NEW.received_at is distinct from OLD.received_at then
        raise exception 'received_at of a private row cannot move';
    end if;
    if TG_OP = 'INSERT' and NEW.received_at > now() + interval '5 minutes' then
        raise exception 'received_at cannot be in the future';
    end if;
    if TG_OP = 'UPDATE' and NEW.received_at is distinct from OLD.received_at
       and NEW.received_at > now() + interval '5 minutes' then
        raise exception 'received_at cannot be in the future';
    end if;
    if NEW.conversation_id is not null then
        select visibility into thread_visibility
        from conv_threads
        where tenant_id = NEW.tenant_id and id = NEW.conversation_id;
        if thread_visibility is not null and NEW.visibility is distinct from thread_visibility then
            raise exception 'an interaction must have its thread visibility';
        end if;
    end if;
    if NEW.visibility is distinct from 'private'
       and exists (select 1 from conv_private_kinds where kind = NEW.kind) then
        raise exception 'a private kind requires private visibility';
    end if;
    if NEW.visibility = 'private' and NEW.text <> '' then
        base := least(NEW.received_at, now());
        cap := kazsocial_private_text_max_age(NEW.tenant_id);
        writing_text := TG_OP = 'INSERT';
        expiry_changed := TG_OP = 'INSERT';
        if TG_OP = 'UPDATE' then
            writing_text := NEW.text is distinct from OLD.text;
            expiry_changed := NEW.text_expires_at is distinct from OLD.text_expires_at;
        end if;
        if NEW.text_expires_at is not null and (writing_text or expiry_changed) then
            if NEW.text_expires_at > base + interval '30 days' then
                raise exception 'private text expiry is past 30 days';
            end if;
            if NEW.text_expires_at > base + cap then
                raise exception 'private text expiry exceeds the organisation setting';
            end if;
        end if;
        has_right := (NEW.text_expires_at is not null and NEW.text_expires_at > now()
                      and NEW.text_expires_at <= base + interval '30 days'
                      and NEW.text_expires_at <= base + cap)
            or kazsocial_private_text_consented(
                NEW.tenant_id, NEW.consent_record_id,
                kazsocial_person_digest(NEW.tenant_id, NEW.person_id),
                'store_private_text',
                kazsocial_person_returned_at(NEW.tenant_id, NEW.person_id));
        if not has_right then
            if writing_text then
                raise exception 'private text needs consent or expiry';
            end if;
            NEW.text := '';
        end if;
    end if;
    return NEW;
end;
$$;

create trigger conv_interactions_private_text
    before insert or update on conv_interactions
    for each row execute function kazsocial_guard_private_text();

create function kazsocial_guard_thread_visibility()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP = 'UPDATE' and NEW.visibility is distinct from OLD.visibility then
        if exists (
            select 1 from conv_interactions
            where tenant_id = NEW.tenant_id and conversation_id = NEW.id
        ) then
            raise exception 'thread visibility cannot change while it has interactions';
        end if;
        if OLD.visibility = 'private' and NEW.visibility is distinct from 'private' then
            raise exception 'private thread visibility cannot become public';
        end if;
    end if;
    return NEW;
end;
$$;

create trigger conv_threads_visibility
    before update on conv_threads
    for each row execute function kazsocial_guard_thread_visibility();

-- A withdrawal or a refusal clears every text that cites the record, expiry or not.
create function kazsocial_consent_update_clears_private_text()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_interactions i
        set text = ''
        where i.tenant_id = NEW.tenant_id
          and i.consent_record_id = NEW.id
          and i.text <> ''
          and not kazsocial_private_text_consented(
              i.tenant_id, i.consent_record_id, kazsocial_person_digest(i.tenant_id, i.person_id));
    return NEW;
end;
$$;

create trigger consent_records_clear_private_text
    after update of granted, withdrawn_at, purpose, subject_kind, subject_key_hash
    on consent_records
    for each row execute function kazsocial_consent_update_clears_private_text();

create function kazsocial_consent_delete_clears_private_text()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_interactions
        set text = ''
        where tenant_id = OLD.tenant_id
          and consent_record_id = OLD.id
          and text <> '';
    return OLD;
end;
$$;

create trigger consent_records_delete_private_text
    before delete on consent_records
    for each row execute function kazsocial_consent_delete_clears_private_text();

-- A new digest that no longer matches the consent clears text with no unexpired expiry.
create function kazsocial_person_digest_clears_private_text()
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
          and not kazsocial_private_text_consented(
              i.tenant_id, i.consent_record_id, kazsocial_person_digest(i.tenant_id, i.person_id));
    return NEW;
end;
$$;

create trigger conv_people_digest_private_text
    after update of subject_key_hash on conv_people
    for each row execute function kazsocial_person_digest_clears_private_text();

-- Forgetting the person clears every private text of that person, expiry or not.
create function kazsocial_forget_person_private_text()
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
    for each row execute function kazsocial_forget_person_private_text();

-- The connected account's id on the network. User metrics call this.
create function kazsocial_account_external_id(p_tenant uuid, p_account uuid)
    returns text
    language sql
    stable
    as $$
    select external_id from conv_accounts where tenant_id = p_tenant and id = p_account;
$$;

-- After a reply is handled, refused or dismissed. An expiry alone does not keep the text.
create function kazsocial_release_interaction_text(p_tenant uuid, p_interaction uuid)
    returns void
    language plpgsql
    as $$
begin
    update conv_interactions i
        set text = ''
        where i.tenant_id = p_tenant
          and i.id = p_interaction
          and i.visibility = 'private'
          and not kazsocial_private_text_consented(
              i.tenant_id, i.consent_record_id, kazsocial_person_digest(i.tenant_id, i.person_id));
end;
$$;

-- Tombstone of a deletion on a network. No content.
-- The row stays until the connected account is deleted (on delete cascade).
-- lifted_at is set when the network says the person or the content is
-- available again. Deleted content cannot be lifted. A deleted person can,
-- when the account is reactivated. Old text is never written back.
-- The 24-hour job does not remove the row. When the account goes, there
-- is no row left to re-ingest into.
-- post_key is the keyed digest the application computes. Empty for a person.
create table conv_network_deletions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    subject text not null check (subject in ('content', 'person')),
    kind text not null check (kind in ('deleted', 'withheld', 'protected', 'suspended')),
    network_at timestamptz not null,
    received_at timestamptz not null default now(),
    handled_at timestamptz,
    lifted_at timestamptz,
    post_key text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, account_id, external_id, subject),
    constraint conv_network_deletions_lift_kind check (
        lifted_at is null or subject = 'person' or kind <> 'deleted'),
    constraint conv_network_deletions_lift_time check (
        lifted_at is null or lifted_at >= network_at),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index conv_network_deletions_tenant_idx on conv_network_deletions (tenant_id, created_at);
create trigger conv_network_deletions_touch before update on conv_network_deletions
    for each row execute function kazsocial_touch_updated_at();
alter table conv_network_deletions enable row level security;
alter table conv_network_deletions force row level security;
create policy conv_network_deletions_tenant on conv_network_deletions using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create function kazsocial_network_deletion_exists(
    p_tenant uuid, p_account uuid, p_external text, p_subject text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_network_deletions
        where tenant_id = p_tenant
          and account_id = p_account
          and external_id = p_external
          and subject = p_subject);
$$;

-- The tombstone still blocks new text. A lifted row does not.
create function kazsocial_network_deletion_active(
    p_tenant uuid, p_account uuid, p_external text, p_subject text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_network_deletions
        where tenant_id = p_tenant
          and account_id = p_account
          and external_id = p_external
          and subject = p_subject
          and lifted_at is null);
$$;

create function kazsocial_person_by_external(p_tenant uuid, p_account uuid, p_external text)
    returns uuid
    language sql
    stable
    as $$
    select id from conv_people
    where tenant_id = p_tenant
      and account_id = p_account
      and external_user_id = p_external;
$$;

create function kazsocial_interaction_ids(p_tenant uuid, p_account uuid, p_external text)
    returns setof uuid
    language sql
    stable
    as $$
    select id from conv_interactions
    where tenant_id = p_tenant
      and account_id = p_account
      and external_id = p_external;
$$;

create function kazsocial_person_interaction_ids(
    p_tenant uuid, p_account uuid, p_external text)
    returns setof uuid
    language sql
    stable
    as $$
    select i.id
    from conv_interactions i
    join conv_people p
      on p.tenant_id = i.tenant_id and p.id = i.person_id
    where i.tenant_id = p_tenant
      and i.account_id = p_account
      and p.external_user_id = p_external;
$$;

-- Clears this module's copy only. Other modules trigger on this table themselves.
create function kazsocial_apply_network_deletion()
    returns trigger
    language plpgsql
    as $$
declare
    person uuid;
begin
    if TG_OP = 'INSERT' and NEW.lifted_at is not null then
        raise exception 'a deletion is lifted by a later update';
    end if;
    if TG_OP = 'UPDATE' and (
        OLD.account_id is distinct from NEW.account_id
        or OLD.external_id is distinct from NEW.external_id
        or OLD.subject is distinct from NEW.subject) then
        raise exception 'a tombstone does not change what it names';
    end if;
    if TG_OP = 'UPDATE' and OLD.subject = 'content' and OLD.kind = 'deleted'
       and NEW.kind is distinct from 'deleted' then
        raise exception 'deleted content stays deleted';
    end if;
    if TG_OP = 'UPDATE' and NEW.kind = 'deleted' and OLD.kind is distinct from 'deleted' then
        NEW.lifted_at := null;
    end if;
    if TG_OP = 'UPDATE' and NEW.lifted_at is not null then
        if NEW.lifted_at > now() then
            raise exception 'a lift is not in the future';
        end if;
        if OLD.lifted_at is not null and NEW.lifted_at is distinct from OLD.lifted_at then
            raise exception 'a lift is not moved';
        end if;
        if OLD.lifted_at is null and NEW.subject = 'content' and (
            OLD.kind = 'deleted' or NEW.kind = 'deleted') then
            raise exception 'deleted content cannot be lifted';
        end if;
        if OLD.lifted_at is null and NEW.lifted_at < NEW.network_at then
            raise exception 'a lift is not before the deletion';
        end if;
        if not (NEW.subject = 'content' and NEW.kind = 'deleted'
                and OLD.kind is distinct from 'deleted') then
            return NEW;
        end if;
    end if;
    if TG_OP = 'UPDATE' and OLD.lifted_at is null
       and not (NEW.subject = 'content' and NEW.kind = 'deleted'
                and OLD.kind is distinct from 'deleted') then
        return NEW;
    end if;
    if NEW.subject = 'content' then
        update conv_interactions
            set text = '',
                deleted_on_network_at = coalesce(deleted_on_network_at, NEW.network_at)
            where tenant_id = NEW.tenant_id
              and account_id = NEW.account_id
              and external_id = NEW.external_id;
        delete from conv_inbox_items i
            using conv_interactions n
            where i.tenant_id = n.tenant_id
              and i.interaction_id = n.id
              and n.tenant_id = NEW.tenant_id
              and n.account_id = NEW.account_id
              and n.external_id = NEW.external_id;
    elsif NEW.subject = 'person' then
        person := kazsocial_person_by_external(
            NEW.tenant_id, NEW.account_id, NEW.external_id);
        if person is not null then
            update conv_people
                set handle = '',
                    display_name = '',
                    deleted_on_network_at = coalesce(deleted_on_network_at, NEW.network_at)
                where tenant_id = NEW.tenant_id and id = person;
            delete from conv_handles where tenant_id = NEW.tenant_id and person_id = person;
            update conv_interactions
                set text = '',
                    deleted_on_network_at = coalesce(deleted_on_network_at, NEW.network_at)
                where tenant_id = NEW.tenant_id and person_id = person;
        end if;
    end if;
    if NEW.handled_at is null then
        NEW.handled_at := now();
    end if;
    return NEW;
end;
$$;

create trigger conv_network_deletions_apply
    before insert or update on conv_network_deletions
    for each row execute function kazsocial_apply_network_deletion();

-- A person who was deleted stays recognisable and unnamed.
create function kazsocial_guard_deleted_person()
    returns trigger
    language plpgsql
    as $$
begin
    if exists (
        select 1 from conv_network_deletions d
        where d.tenant_id = NEW.tenant_id
          and d.account_id = NEW.account_id
          and d.subject = 'person'
          and d.external_id = NEW.external_user_id
          and d.lifted_at is null
    ) then
        NEW.handle := '';
        NEW.display_name := '';
        if NEW.deleted_on_network_at is null then
            NEW.deleted_on_network_at := now();
        end if;
    end if;
    if TG_OP = 'UPDATE' and OLD.deleted_on_network_at is not null then
        NEW.deleted_on_network_at := OLD.deleted_on_network_at;
        if not exists (
            select 1 from conv_network_deletions d
            where d.tenant_id = NEW.tenant_id
              and d.account_id = NEW.account_id
              and d.subject = 'person'
              and d.external_id = NEW.external_user_id
              and d.lifted_at is not null
        ) then
            NEW.handle := '';
            NEW.display_name := '';
        end if;
    end if;
    return NEW;
end;
$$;

create trigger conv_people_deleted_on_network
    before insert or update on conv_people
    for each row execute function kazsocial_guard_deleted_person();
