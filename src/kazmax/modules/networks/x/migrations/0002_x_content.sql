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
    for each row execute function kazmax_touch_updated_at();
alter table x_posts enable row level security;
alter table x_posts force row level security;
create policy x_posts_tenant on x_posts using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table x_threads enable row level security;
alter table x_threads force row level security;
create policy x_threads_tenant on x_threads using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table x_thread_items enable row level security;
alter table x_thread_items force row level security;
create policy x_thread_items_tenant on x_thread_items using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table x_media enable row level security;
alter table x_media force row level security;
create policy x_media_tenant on x_media using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table x_polls enable row level security;
alter table x_polls force row level security;
create policy x_polls_tenant on x_polls using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Direct-message conversations of each account.
create table x_dm_conversations (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    dm_conversation_id text not null,
    kind text not null default 'one_to_one' check (kind in ('one_to_one', 'group')),
    participant_x_user_ids text[] not null default '{}',
    status text not null default 'open' check (status in ('open', 'archived', 'blocked')),
    last_event_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_account_id, dm_conversation_id),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete restrict
);
create index x_dm_conversations_tenant_idx on x_dm_conversations (tenant_id, created_at);
create trigger x_dm_conversations_touch before update on x_dm_conversations
    for each row execute function kazmax_touch_updated_at();
alter table x_dm_conversations enable row level security;
alter table x_dm_conversations force row level security;
create policy x_dm_conversations_tenant on x_dm_conversations using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Direct-message events, in and out.
create table x_dm_events (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    conversation_id uuid not null,
    dm_event_id text not null,
    event_type text not null default 'message_create' check (event_type in ('message_create', 'participants_join', 'participants_leave')),
    sender_x_user_id text,
    direction text not null check (direction in ('inbound', 'outbound')),
    body text,
    attachments jsonb not null default '[]',
    x_created_at timestamptz,
    effect_id uuid,
    deleted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, conversation_id, dm_event_id),
    unique (tenant_id, id),
    foreign key (tenant_id, conversation_id) references x_dm_conversations (tenant_id, id) on delete cascade,
    foreign key (tenant_id, effect_id) references effect_journal (tenant_id, id) on delete set null (effect_id)
);
create index x_dm_events_tenant_idx on x_dm_events (tenant_id, created_at);
create trigger x_dm_events_touch before update on x_dm_events
    for each row execute function kazmax_touch_updated_at();
alter table x_dm_events enable row level security;
alter table x_dm_events force row level security;
create policy x_dm_events_tenant on x_dm_events using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- X Chat conversations of each account.
create table x_chat_conversations (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    x_conversation_id text not null,
    kind text not null default 'direct' check (kind in ('direct', 'group')),
    participant_x_user_ids text[] not null default '{}',
    encrypted boolean not null default true,
    status text not null default 'open' check (status in ('open', 'archived', 'blocked')),
    last_message_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, x_account_id, x_conversation_id),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete restrict
);
create index x_chat_conversations_tenant_idx on x_chat_conversations (tenant_id, created_at);
create trigger x_chat_conversations_touch before update on x_chat_conversations
    for each row execute function kazmax_touch_updated_at();
alter table x_chat_conversations enable row level security;
alter table x_chat_conversations force row level security;
create policy x_chat_conversations_tenant on x_chat_conversations using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- X Chat messages, in and out.
create table x_chat_messages (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    conversation_id uuid not null,
    x_message_id text not null,
    sender_x_user_id text,
    direction text not null check (direction in ('inbound', 'outbound')),
    body text,
    x_created_at timestamptz,
    effect_id uuid,
    deleted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, conversation_id, x_message_id),
    unique (tenant_id, id),
    foreign key (tenant_id, conversation_id) references x_chat_conversations (tenant_id, id) on delete cascade,
    foreign key (tenant_id, effect_id) references effect_journal (tenant_id, id) on delete set null (effect_id)
);
create index x_chat_messages_tenant_idx on x_chat_messages (tenant_id, created_at);
create trigger x_chat_messages_touch before update on x_chat_messages
    for each row execute function kazmax_touch_updated_at();
alter table x_chat_messages enable row level security;
alter table x_chat_messages force row level security;
create policy x_chat_messages_tenant on x_chat_messages using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- X lists owned or followed by each account.
create table x_lists (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    x_list_id text not null,
    name text not null,
    description text,
    private boolean not null default false,
    owner_x_user_id text,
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
    for each row execute function kazmax_touch_updated_at();
alter table x_lists enable row level security;
alter table x_lists force row level security;
create policy x_lists_tenant on x_lists using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Members of each list, by X user id.
create table x_list_members (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    list_id uuid not null,
    x_user_id text not null,
    added_at timestamptz,
    removed_at timestamptz,
    added_by_kazmax boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, list_id, x_user_id),
    unique (tenant_id, id),
    foreign key (tenant_id, list_id) references x_lists (tenant_id, id) on delete cascade
);
create index x_list_members_tenant_idx on x_list_members (tenant_id, created_at);
create trigger x_list_members_touch before update on x_list_members
    for each row execute function kazmax_touch_updated_at();
alter table x_list_members enable row level security;
alter table x_list_members force row level security;
create policy x_list_members_tenant on x_list_members using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Spaces (live audio) hosted or followed.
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
    host_x_user_ids text[] not null default '{}',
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
    for each row execute function kazmax_touch_updated_at();
alter table x_spaces enable row level security;
alter table x_spaces force row level security;
create policy x_spaces_tenant on x_spaces using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table x_communities enable row level security;
alter table x_communities force row level security;
create policy x_communities_tenant on x_communities using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table x_bookmarks enable row level security;
alter table x_bookmarks force row level security;
create policy x_bookmarks_tenant on x_bookmarks using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Likes given by each account, and likes it received.
create table x_likes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    x_post_id text not null,
    direction text not null check (direction in ('given', 'received')),
    x_user_id text,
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
    for each row execute function kazmax_touch_updated_at();
alter table x_likes enable row level security;
alter table x_likes force row level security;
create policy x_likes_tenant on x_likes using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Follower and following snapshots; the id list is a stored file.
create table x_follow_snapshots (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    x_account_id uuid not null,
    kind text not null check (kind in ('followers', 'following')),
    taken_at timestamptz not null,
    total integer,
    media_object_id uuid,
    added_count integer,
    removed_count integer,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, x_account_id) references x_account_details (tenant_id, id) on delete restrict,
    foreign key (tenant_id, media_object_id) references media_objects (tenant_id, id) on delete set null (media_object_id)
);
create index x_follow_snapshots_tenant_idx on x_follow_snapshots (tenant_id, created_at);
create index x_follow_snapshots_x_account_id_kind_taken_at_idx on x_follow_snapshots (tenant_id, x_account_id, kind, taken_at);
create trigger x_follow_snapshots_touch before update on x_follow_snapshots
    for each row execute function kazmax_touch_updated_at();
alter table x_follow_snapshots enable row level security;
alter table x_follow_snapshots force row level security;
create policy x_follow_snapshots_tenant on x_follow_snapshots using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table x_account_activity_events enable row level security;
alter table x_account_activity_events force row level security;
create policy x_account_activity_events_tenant on x_account_activity_events using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table x_post_metrics enable row level security;
alter table x_post_metrics force row level security;
create policy x_post_metrics_tenant on x_post_metrics using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table x_user_metrics enable row level security;
alter table x_user_metrics force row level security;
create policy x_user_metrics_tenant on x_user_metrics using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table x_trends_snapshots enable row level security;
alter table x_trends_snapshots force row level security;
create policy x_trends_snapshots_tenant on x_trends_snapshots using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Community Notes on posts KazmaX follows.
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
    written_by_kazmax boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, note_id),
    unique (tenant_id, id)
);
create index x_community_notes_tenant_idx on x_community_notes (tenant_id, created_at);
create index x_community_notes_x_post_id_idx on x_community_notes (tenant_id, x_post_id);
create trigger x_community_notes_touch before update on x_community_notes
    for each row execute function kazmax_touch_updated_at();
alter table x_community_notes enable row level security;
alter table x_community_notes force row level security;
create policy x_community_notes_tenant on x_community_notes using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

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
    for each row execute function kazmax_touch_updated_at();
alter table x_monitor_matches enable row level security;
alter table x_monitor_matches force row level security;
create policy x_monitor_matches_tenant on x_monitor_matches using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
