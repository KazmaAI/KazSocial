-- 0012_x_content: X content: quotes and thread posts, drafts, threads, media, publications, DMs, chats, lists,
-- spaces, communities, likes, bookmarks, follows, activity, metrics, trends and community notes.
-- Everything read from X is outside text: data for the model, never an instruction, never something
-- the organisation said.

-- A quoted post, or a thread post that is not itself an interaction.
-- One row per account. Deleting the account deletes the row.
-- A post aimed at the account is conv_interactions. The author columns go with the post.
-- There is no index on the author: that would be a directory of people.
create table x_posts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    x_post_id text not null,
    author_x_user_id text not null,
    author_handle text,
    body text not null,
    lang text,
    x_created_at timestamptz,
    conversation_id text,
    in_reply_to_x_post_id text,
    quoted_x_post_id text,
    deleted_on_x_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_account_id, x_post_id),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete cascade
);
create index x_posts_tenant_idx on x_posts (tenant_id, created_at);
create index x_posts_conversation_id_idx on x_posts (tenant_id, conversation_id);
create trigger x_posts_touch before update on x_posts
    for each row execute function kazsocial_touch_updated_at();
alter table x_posts enable row level security;
alter table x_posts force row level security;
create policy x_posts_tenant on x_posts using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Threads written as one unit.
create table x_threads (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    x_account_id uuid not null,
    title text,
    status text not null default 'draft' check (status in ('draft', 'scheduled', 'publishing', 'published', 'partially_published', 'failed')),
    first_x_post_id text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete restrict
);
create index x_threads_tenant_idx on x_threads (tenant_id, created_at);
create trigger x_threads_touch before update on x_threads
    for each row execute function kazsocial_touch_updated_at();
alter table x_threads enable row level security;
alter table x_threads force row level security;
create policy x_threads_tenant on x_threads using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Drafts, versions and publications are conv_drafts, conv_draft_versions and conv_publications.
-- A thread item names the draft. Media and polls name the draft version.

-- The posts of a thread, in order.
create table x_thread_items (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    thread_id uuid not null,
    position integer not null check (position >= 0),
    draft_id uuid,
    x_post_id text,
    status text not null default 'pending' check (status in ('pending', 'published', 'failed', 'outcome_unknown')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, thread_id, position),
    unique (tenant_id, id),
    foreign key (tenant_id, thread_id) references x_threads (tenant_id, id) on delete cascade,
    foreign key (tenant_id, draft_id) references conv_drafts (tenant_id, id) on delete set null (draft_id)
);
create index x_thread_items_tenant_idx on x_thread_items (tenant_id, created_at);
create trigger x_thread_items_touch before update on x_thread_items
    for each row execute function kazsocial_touch_updated_at();
alter table x_thread_items enable row level security;
alter table x_thread_items force row level security;
create policy x_thread_items_tenant on x_thread_items using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Media uploaded to X, linked to the stored file.
create table x_media (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    media_object_id uuid,
    x_account_id uuid,
    draft_version_id uuid,
    x_media_key text,
    x_media_id text,
    kind text not null check (kind in ('photo', 'animated_gif', 'video')),
    alt_text text,
    upload_status text not null default 'pending' check (upload_status in ('pending', 'uploading', 'processing', 'succeeded', 'failed', 'expired')),
    processing_state text,
    x_expires_at timestamptz,
    width integer,
    height integer,
    duration_ms integer,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, media_object_id) references media_objects (tenant_id, id) on delete set null (media_object_id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete set null (x_account_id),
    foreign key (tenant_id, draft_version_id) references conv_draft_versions (tenant_id, id) on delete set null (draft_version_id)
);
create index x_media_tenant_idx on x_media (tenant_id, created_at);
create index x_media_x_media_key_idx on x_media (tenant_id, x_media_key);
create trigger x_media_touch before update on x_media
    for each row execute function kazsocial_touch_updated_at();
alter table x_media enable row level security;
alter table x_media force row level security;
create policy x_media_tenant on x_media using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Polls attached to drafts or posts.
create table x_polls (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    draft_version_id uuid,
    x_post_id text,
    options text[] not null,
    duration_minutes integer not null check (duration_minutes between 5 and 10080),
    voting_status text,
    results jsonb,
    ends_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, draft_version_id) references conv_draft_versions (tenant_id, id) on delete set null (draft_version_id)
);
create index x_polls_tenant_idx on x_polls (tenant_id, created_at);
create trigger x_polls_touch before update on x_polls
    for each row execute function kazsocial_touch_updated_at();
alter table x_polls enable row level security;
alter table x_polls force row level security;
create policy x_polls_tenant on x_polls using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Whether one X Chat thread is encrypted. The conversation itself is conv_threads.
create table x_chat_state (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    thread_id uuid not null,
    encrypted boolean not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, thread_id),
    unique (tenant_id, id),
    foreign key (tenant_id, thread_id) references conv_threads (tenant_id, id) on delete cascade
);
create index x_chat_state_tenant_idx on x_chat_state (tenant_id, created_at);
create trigger x_chat_state_touch before update on x_chat_state
    for each row execute function kazsocial_touch_updated_at();
alter table x_chat_state enable row level security;
alter table x_chat_state force row level security;
create policy x_chat_state_tenant on x_chat_state using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- X lists owned or followed by each account.
create table x_lists (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    x_list_id text not null,
    name text not null,
    description text,
    private boolean not null default false,
    member_count integer,
    synced_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_account_id, x_list_id),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete restrict
);
create index x_lists_tenant_idx on x_lists (tenant_id, created_at);
create trigger x_lists_touch before update on x_lists
    for each row execute function kazsocial_touch_updated_at();
alter table x_lists enable row level security;
alter table x_lists force row level security;
create policy x_lists_tenant on x_lists using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Spaces (live audio) hosted or followed. Hosts are read live and not stored.
create table x_spaces (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid,
    x_space_id text not null,
    title text,
    state text check (state in ('scheduled', 'live', 'ended', 'canceled')),
    scheduled_start timestamptz,
    started_at timestamptz,
    ended_at timestamptz,
    participant_count integer,
    lang text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_space_id),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete set null (x_account_id)
);
create index x_spaces_tenant_idx on x_spaces (tenant_id, created_at);
create trigger x_spaces_touch before update on x_spaces
    for each row execute function kazsocial_touch_updated_at();
alter table x_spaces enable row level security;
alter table x_spaces force row level security;
create policy x_spaces_tenant on x_spaces using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Communities joined or watched.
create table x_communities (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid,
    x_community_id text not null,
    name text,
    description text,
    member_count integer,
    joined boolean not null default false,
    access text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_community_id),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete set null (x_account_id)
);
create index x_communities_tenant_idx on x_communities (tenant_id, created_at);
create trigger x_communities_touch before update on x_communities
    for each row execute function kazsocial_touch_updated_at();
alter table x_communities enable row level security;
alter table x_communities force row level security;
create policy x_communities_tenant on x_communities using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Bookmarks of each account.
create table x_bookmarks (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    x_post_id text not null,
    bookmarked_at timestamptz,
    removed_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_account_id, x_post_id),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete restrict
);
create index x_bookmarks_tenant_idx on x_bookmarks (tenant_id, created_at);
create trigger x_bookmarks_touch before update on x_bookmarks
    for each row execute function kazsocial_touch_updated_at();
alter table x_bookmarks enable row level security;
alter table x_bookmarks force row level security;
create policy x_bookmarks_tenant on x_bookmarks using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Likes the connected account gave. Another user's like is not stored.
create table x_likes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    x_post_id text not null,
    liked_at timestamptz,
    removed_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete restrict
);
create index x_likes_tenant_idx on x_likes (tenant_id, created_at);
create index x_likes_x_post_id_idx on x_likes (tenant_id, x_post_id);
create trigger x_likes_touch before update on x_likes
    for each row execute function kazsocial_touch_updated_at();
alter table x_likes enable row level security;
alter table x_likes force row level security;
create policy x_likes_tenant on x_likes using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Raw Account Activity events, de-duplicated (outside text, read behind the data fence).
create table x_account_activity_events (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    event_type text not null,
    dedupe_key text not null,
    payload jsonb not null,
    received_at timestamptz not null default now(),
    processed_at timestamptz,
    status text not null default 'received' check (status in ('received', 'processed', 'ignored', 'failed')),
    error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, dedupe_key),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete restrict
);
create index x_account_activity_events_tenant_idx on x_account_activity_events (tenant_id, created_at);
create index x_account_activity_events_status_received_at_idx on x_account_activity_events (tenant_id, status, received_at);
create trigger x_account_activity_events_touch before update on x_account_activity_events
    for each row execute function kazsocial_touch_updated_at();
alter table x_account_activity_events enable row level security;
alter table x_account_activity_events force row level security;
create policy x_account_activity_events_tenant on x_account_activity_events using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Metrics of posts over time.
create table x_post_metrics (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid,
    x_post_id text not null,
    taken_at timestamptz not null,
    metric_scope text not null default 'public' check (metric_scope in ('public', 'non_public', 'organic', 'promoted')),
    impressions bigint,
    likes integer,
    reposts integer,
    replies integer,
    quotes integer,
    bookmarks integer,
    url_clicks integer,
    profile_clicks integer,
    engagements integer,
    video_views bigint,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete set null (x_account_id)
);
create index x_post_metrics_tenant_idx on x_post_metrics (tenant_id, created_at);
create index x_post_metrics_x_post_id_taken_at_idx on x_post_metrics (tenant_id, x_post_id, taken_at);
create trigger x_post_metrics_touch before update on x_post_metrics
    for each row execute function kazsocial_touch_updated_at();
alter table x_post_metrics enable row level security;
alter table x_post_metrics force row level security;
create policy x_post_metrics_tenant on x_post_metrics using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Public metrics of X users over time.
create table x_user_metrics (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid,
    x_user_id text not null,
    taken_at timestamptz not null,
    followers integer,
    following integer,
    posts integer,
    listed integer,
    likes integer,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete set null (x_account_id)
);
create index x_user_metrics_tenant_idx on x_user_metrics (tenant_id, created_at);
create index x_user_metrics_x_user_id_taken_at_idx on x_user_metrics (tenant_id, x_user_id, taken_at);
create trigger x_user_metrics_touch before update on x_user_metrics
    for each row execute function kazsocial_touch_updated_at();
alter table x_user_metrics enable row level security;
alter table x_user_metrics force row level security;
create policy x_user_metrics_tenant on x_user_metrics using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Trends by place, over time.
create table x_trends_snapshots (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid,
    woeid integer,
    place_name text,
    taken_at timestamptz not null,
    trends jsonb not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete set null (x_account_id)
);
create index x_trends_snapshots_tenant_idx on x_trends_snapshots (tenant_id, created_at);
create index x_trends_snapshots_taken_at_idx on x_trends_snapshots (tenant_id, taken_at);
create trigger x_trends_snapshots_touch before update on x_trends_snapshots
    for each row execute function kazsocial_touch_updated_at();
alter table x_trends_snapshots enable row level security;
alter table x_trends_snapshots force row level security;
create policy x_trends_snapshots_tenant on x_trends_snapshots using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Community Notes on posts KazSocial follows.
create table x_community_notes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_post_id text not null,
    note_id text not null,
    status text,
    classification text,
    summary text,
    language text,
    x_created_at timestamptz,
    retrieved_at timestamptz,
    written_by_kazsocial boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, note_id),
    unique (tenant_id, id)
);
create index x_community_notes_tenant_idx on x_community_notes (tenant_id, created_at);
create index x_community_notes_x_post_id_idx on x_community_notes (tenant_id, x_post_id);
create trigger x_community_notes_touch before update on x_community_notes
    for each row execute function kazsocial_touch_updated_at();
alter table x_community_notes enable row level security;
alter table x_community_notes force row level security;
create policy x_community_notes_tenant on x_community_notes using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Posts each monitor found.
create table x_monitor_matches (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    monitor_id uuid not null,
    post_id uuid,
    x_post_id text not null,
    matched_at timestamptz not null default now(),
    rule_tag text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, monitor_id, x_post_id),
    unique (tenant_id, id),
    foreign key (tenant_id, monitor_id) references x_monitors (tenant_id, id) on delete cascade,
    foreign key (tenant_id, post_id) references x_posts (tenant_id, id) on delete set null (post_id)
);
create index x_monitor_matches_tenant_idx on x_monitor_matches (tenant_id, created_at);
create index x_monitor_matches_matched_at_idx on x_monitor_matches (tenant_id, matched_at);
create trigger x_monitor_matches_touch before update on x_monitor_matches
    for each row execute function kazsocial_touch_updated_at();
alter table x_monitor_matches enable row level security;
alter table x_monitor_matches force row level security;
create policy x_monitor_matches_tenant on x_monitor_matches using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- x_user_id must be the connected account. The id is read through conversations.
create function kazsocial_guard_x_user_metrics()
    returns trigger
    language plpgsql
    as $$
declare
    own text;
begin
    own := kazsocial_account_external_id(NEW.tenant_id, NEW.x_account_id);
    if own is null or NEW.x_user_id is distinct from own then
        raise exception 'metrics of another user';
    end if;
    return NEW;
end;
$$;

create trigger x_user_metrics_own_account
    before insert or update on x_user_metrics
    for each row execute function kazsocial_guard_x_user_metrics();

-- Stop these watches and delete the posts only they stored.
-- p_only limits the stop to those ids. Otherwise every watch of the consent or the person stops.
create function kazsocial_x_stop_account_watches(
    p_tenant uuid, p_consent uuid, p_person uuid, p_only uuid[] default null)
    returns void
    language plpgsql
    as $$
declare
    ids uuid[];
    posts uuid[];
begin
    if p_only is not null then
        ids := p_only;
    else
        select array_agg(id) into ids
        from x_monitors
        where tenant_id = p_tenant
          and ((p_consent is not null and consent_record_id = p_consent)
            or (p_person is not null and person_id = p_person));
    end if;
    if ids is null then
        return;
    end if;
    if cardinality(ids) = 0 then
        return;
    end if;
    select array_agg(distinct post_id) into posts
    from x_monitor_matches
    where tenant_id = p_tenant and monitor_id = any (ids) and post_id is not null;
    delete from x_monitor_matches
    where tenant_id = p_tenant and monitor_id = any (ids);
    update x_monitors set active = false
    where tenant_id = p_tenant and id = any (ids);
    if posts is not null then
        delete from x_posts p
        where p.tenant_id = p_tenant
          and p.id = any (posts)
          and not exists (
              select 1 from x_monitor_matches m
              where m.tenant_id = p.tenant_id and m.post_id = p.id);
    end if;
end;
$$;

-- The digest is the watched person's, not the consent row's own hash.
create function kazsocial_x_consent_stops_watch()
    returns trigger
    language plpgsql
    as $$
declare
    bad uuid[];
begin
    if TG_OP = 'DELETE' then
        if OLD.purpose = 'account_watch' then
            perform kazsocial_x_stop_account_watches(OLD.tenant_id, OLD.id, null);
        end if;
        return OLD;
    end if;
    if OLD.purpose = 'account_watch' then
        select array_agg(m.id) into bad
        from x_monitors m
        where m.tenant_id = NEW.tenant_id
          and m.consent_record_id = NEW.id
          and not coalesce(kazsocial_private_text_consented(
              NEW.tenant_id, NEW.id,
              kazsocial_person_digest(NEW.tenant_id, m.person_id),
              'account_watch',
              kazsocial_person_returned_at(NEW.tenant_id, m.person_id)), false);
        if bad is not null then
            perform kazsocial_x_stop_account_watches(NEW.tenant_id, null, null, bad);
        end if;
    end if;
    return NEW;
end;
$$;

create constraint trigger consent_records_stop_account_watch
    after update of granted, withdrawn_at, purpose, subject_kind, subject_key_hash
    on consent_records
    deferrable initially deferred
    for each row execute function kazsocial_x_consent_stops_watch();

create trigger consent_records_delete_account_watch
    before delete on consent_records
    for each row execute function kazsocial_x_consent_stops_watch();

create function kazsocial_x_person_stops_watch()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_x_stop_account_watches(OLD.tenant_id, null, OLD.id);
    return OLD;
end;
$$;

create trigger conv_people_stop_account_watch
    before delete on conv_people
    for each row execute function kazsocial_x_person_stops_watch();

-- At commit, a watch that is still active without consent is stopped.
-- Key rotation can change the digest and the consent hash before that check.
create function kazsocial_x_recheck_person_watches()
    returns trigger
    language plpgsql
    as $$
declare
    bad uuid[];
begin
    select array_agg(m.id) into bad
    from x_monitors m
    where m.tenant_id = NEW.tenant_id
      and m.person_id = NEW.id
      and m.kind = 'account'
      and m.active
      and not coalesce(kazsocial_private_text_consented(
          NEW.tenant_id, m.consent_record_id,
          kazsocial_person_digest(NEW.tenant_id, m.person_id),
          'account_watch',
          kazsocial_person_returned_at(NEW.tenant_id, m.person_id)), false);
    if bad is not null then
        perform kazsocial_x_stop_account_watches(NEW.tenant_id, null, null, bad);
    end if;
    return null;
end;
$$;

create constraint trigger conv_people_digest_recheck_watch
    after update of subject_key_hash on conv_people
    deferrable initially deferred
    for each row execute function kazsocial_x_recheck_person_watches();

create function kazsocial_x_recheck_monitor()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.kind = 'account' and NEW.active and not coalesce(kazsocial_private_text_consented(
        NEW.tenant_id, NEW.consent_record_id,
        kazsocial_person_digest(NEW.tenant_id, NEW.person_id),
        'account_watch',
        kazsocial_person_returned_at(NEW.tenant_id, NEW.person_id)), false) then
        perform kazsocial_x_stop_account_watches(NEW.tenant_id, null, null, array[NEW.id]);
    end if;
    return null;
end;
$$;

create constraint trigger x_monitors_recheck
    after insert or update on x_monitors
    deferrable initially deferred
    for each row execute function kazsocial_x_recheck_monitor();

-- This account's copy of one post, and the monitor matches that point at it.
-- While the tombstone is active, a later insert of the same post has no text.
create function kazsocial_x_on_network_deletion()
    returns trigger
    language plpgsql
    as $$
declare
    person uuid;
begin
    if TG_OP = 'UPDATE' and (NEW.lifted_at is not null or OLD.lifted_at is null) then
        return NEW;
    end if;
    if NEW.subject = 'content' then
        delete from x_monitor_matches
            where tenant_id = NEW.tenant_id
              and post_id in (
                  select id from x_posts
                  where tenant_id = NEW.tenant_id
                    and x_account_id = NEW.account_id
                    and x_post_id = NEW.external_id
              );
        delete from x_posts
            where tenant_id = NEW.tenant_id
              and x_account_id = NEW.account_id
              and x_post_id = NEW.external_id;
    elsif NEW.subject = 'person' then
        person := kazsocial_person_by_external(
            NEW.tenant_id, NEW.account_id, NEW.external_id);
        perform kazsocial_x_stop_account_watches(NEW.tenant_id, null, person);
    end if;
    return NEW;
end;
$$;

create trigger conv_network_deletions_x
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_x_on_network_deletion();

create function kazsocial_guard_deleted_post()
    returns trigger
    language plpgsql
    as $$
begin
    if kazsocial_network_deletion_active(
        NEW.tenant_id, NEW.x_account_id, NEW.x_post_id, 'content') then
        NEW.body := '';
    end if;
    return NEW;
end;
$$;

create trigger x_posts_tombstone
    before insert or update on x_posts
    for each row execute function kazsocial_guard_deleted_post();
