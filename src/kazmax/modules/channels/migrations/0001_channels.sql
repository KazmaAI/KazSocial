-- 0018_channels_notifications: Channels and notifications: chat-app connections, linked members,
-- messages, the delivery outbox, notification rules and notifications.

-- A bot or app per tenant; its tokens are vault references.
create table channel_connections (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    kind text not null check (kind ~ '^[a-z][a-z0-9_.]*$'),
    name text not null,
    bot_token_ref_id uuid,
    signing_secret_ref_id uuid,
    app_id text,
    external_tenant_ref text,
    webhook_path_hash bytea,
    status text not null default 'active' check (status in ('active', 'disabled', 'failing')),
    last_received_at timestamptz,
    last_sent_at timestamptz,
    last_error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, bot_token_ref_id) references secret_refs (tenant_id, id) on delete set null (bot_token_ref_id),
    foreign key (tenant_id, signing_secret_ref_id) references secret_refs (tenant_id, id) on delete set null (signing_secret_ref_id)
);
create index channel_connections_tenant_idx on channel_connections (tenant_id, created_at);
create unique index channel_connections_route_idx on channel_connections (kind, webhook_path_hash) where webhook_path_hash is not null;
create trigger channel_connections_touch before update on channel_connections
    for each row execute function kazmax_touch_updated_at();
alter table channel_connections enable row level security;
alter table channel_connections force row level security;
create policy channel_connections_tenant on channel_connections using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- A member's verified identity in a chat app.
create table channel_links (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    member_id uuid not null,
    connection_id uuid not null,
    external_user_id text not null,
    external_chat_id text,
    display_name text,
    verification_code_hash bytea,
    verified_at timestamptz,
    revoked_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, connection_id, external_user_id),
    unique (tenant_id, id),
    unique (tenant_id, id, member_id),
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete cascade,
    foreign key (tenant_id, connection_id) references channel_connections (tenant_id, id) on delete cascade
);
create index channel_links_tenant_idx on channel_links (tenant_id, created_at);
create index channel_links_member_id_idx on channel_links (tenant_id, member_id);
create trigger channel_links_touch before update on channel_links
    for each row execute function kazmax_touch_updated_at();
alter table channel_links enable row level security;
alter table channel_links force row level security;
create policy channel_links_tenant on channel_links using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Messages in and out of chat apps. A staff message is not an interaction.
create table channel_messages (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    connection_id uuid not null,
    direction text not null check (direction in ('inbound', 'outbound')),
    external_chat_id text not null,
    external_message_id text,
    member_id uuid,
    kind text not null default 'text' check (kind in ('text', 'card', 'callback', 'command', 'file', 'voice')),
    body text,
    approval_request_id uuid,
    callback_data text,
    effect_id uuid,
    received_at timestamptz,
    sent_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, connection_id, direction, external_message_id),
    unique (tenant_id, id),
    foreign key (tenant_id, connection_id) references channel_connections (tenant_id, id) on delete restrict,
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete set null (member_id),
    foreign key (tenant_id, effect_id) references effect_journal (tenant_id, id) on delete set null (effect_id),
    foreign key (tenant_id, approval_request_id) references approval_requests (tenant_id, id) on delete set null (approval_request_id)
);
create index channel_messages_tenant_idx on channel_messages (tenant_id, created_at);
create index channel_messages_external_chat_id_created_at_idx on channel_messages (tenant_id, external_chat_id, created_at);
create trigger channel_messages_touch before update on channel_messages
    for each row execute function kazmax_touch_updated_at();
alter table channel_messages enable row level security;
alter table channel_messages force row level security;
create policy channel_messages_tenant on channel_messages using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Messages waiting to be sent; a send says whether it was delivered.
create table channel_outbox (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    connection_id uuid not null,
    external_chat_id text not null,
    payload jsonb not null,
    idempotency_key text not null,
    status text not null default 'pending' check (status in ('pending', 'sending', 'sent', 'failed', 'unknown')),
    attempts integer not null default 0,
    next_attempt_at timestamptz not null default now(),
    effect_id uuid,
    sent_at timestamptz,
    error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, idempotency_key),
    unique (tenant_id, id),
    foreign key (tenant_id, connection_id) references channel_connections (tenant_id, id) on delete restrict,
    foreign key (tenant_id, effect_id) references effect_journal (tenant_id, id) on delete set null (effect_id)
);
create index channel_outbox_tenant_idx on channel_outbox (tenant_id, created_at);
create index channel_outbox_status_next_attempt_at_idx on channel_outbox (tenant_id, status, next_attempt_at);
create trigger channel_outbox_touch before update on channel_outbox
    for each row execute function kazmax_touch_updated_at();
alter table channel_outbox enable row level security;
alter table channel_outbox force row level security;
create policy channel_outbox_tenant on channel_outbox using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Who is told about which event, where.
create table notification_rules (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    event_type text not null,
    target_kind text not null check (target_kind in ('role', 'member', 'channel_connection')),
    target_role_id uuid,
    target_member_id uuid,
    target_connection_id uuid,
    channels text[] not null default '{web}',
    min_severity text not null default 'info' check (min_severity in ('info', 'warning', 'critical')),
    language text not null default 'member' check (language in ('member', 'en', 'ar')),
    respect_quiet_hours boolean not null default true,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, target_role_id) references roles (tenant_id, id) on delete set null (target_role_id),
    foreign key (tenant_id, target_member_id) references members (tenant_id, id) on delete set null (target_member_id),
    foreign key (tenant_id, target_connection_id) references channel_connections (tenant_id, id) on delete set null (target_connection_id)
);
create index notification_rules_tenant_idx on notification_rules (tenant_id, created_at);
create index notification_rules_event_type_idx on notification_rules (tenant_id, event_type);
create trigger notification_rules_touch before update on notification_rules
    for each row execute function kazmax_touch_updated_at();
alter table notification_rules enable row level security;
alter table notification_rules force row level security;
create policy notification_rules_tenant on notification_rules using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Notifications sent to members.
create table notifications (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    rule_id uuid,
    member_id uuid not null,
    event_id uuid,
    event_type text not null,
    title_en text,
    title_ar text,
    body_en text,
    body_ar text,
    channel text not null default 'web',
    status text not null default 'pending' check (status in ('pending', 'sent', 'failed', 'read', 'dismissed')),
    sent_at timestamptz,
    read_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, rule_id) references notification_rules (tenant_id, id) on delete set null (rule_id),
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete cascade
);
create index notifications_tenant_idx on notifications (tenant_id, created_at);
create index notifications_member_id_status_idx on notifications (tenant_id, member_id, status);
create trigger notifications_touch before update on notifications
    for each row execute function kazmax_touch_updated_at();
alter table notifications enable row level security;
alter table notifications force row level security;
create policy notifications_tenant on notifications using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Browser and phone push endpoints of each member; their keys are vault references.
create table push_subscriptions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    member_id uuid not null,
    medium text not null default 'web_push' check (medium in ('in_app', 'chat', 'email', 'sms', 'web_push', 'mobile_push', 'webhook', 'voice_call', 'on_call')),
    endpoint text not null,
    key_refs jsonb not null default '{}',
    device_label text not null default '',
    last_used_at timestamptz,
    failure_count integer not null default 0,
    revoked_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, endpoint),
    unique (tenant_id, id),
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete cascade
);
create index push_subscriptions_tenant_idx on push_subscriptions (tenant_id, created_at);
create index push_subscriptions_member_id_idx on push_subscriptions (tenant_id, member_id);
create trigger push_subscriptions_touch before update on push_subscriptions
    for each row execute function kazmax_touch_updated_at();
alter table push_subscriptions enable row level security;
alter table push_subscriptions force row level security;
create policy push_subscriptions_tenant on push_subscriptions using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- One card shows one subject to one linked member.
-- draft_key binds the card to the request's draft. A non-draft card stores
-- shown_digest, the fingerprint of what was shown. Accepted once per member.
-- The card is not the approval: deciding it inserts approval_decisions.
create table channel_approval_cards (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    approval_request_id uuid not null,
    link_id uuid not null,
    member_id uuid not null,
    draft_id uuid,
    draft_version integer,
    shown_digest text not null default '',
    channel text not null default '',
    channel_message_id uuid,
    expires_at timestamptz not null,
    status text not null default 'pending' check (status in ('pending', 'accepted', 'rejected', 'expired', 'void')),
    decided_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    draft_key text generated always as (coalesce(draft_id::text, '')) stored,
    unique (tenant_id, id),
    unique (tenant_id, approval_request_id, link_id),
    constraint channel_approval_cards_draft_version check (
        (draft_id is null) = (draft_version is null)),
    constraint channel_approval_cards_request_draft
        foreign key (tenant_id, approval_request_id, draft_key)
        references approval_requests (tenant_id, id, draft_key) on delete cascade,
    foreign key (tenant_id, link_id, member_id) references channel_links (tenant_id, id, member_id) on delete cascade,
    foreign key (tenant_id, draft_id) references conv_drafts (tenant_id, id) on delete cascade
);
create index channel_approval_cards_tenant_idx on channel_approval_cards (tenant_id, created_at);
create unique index channel_approval_cards_once
    on channel_approval_cards (tenant_id, approval_request_id, member_id)
    where status = 'accepted';
create trigger channel_approval_cards_touch before update on channel_approval_cards
    for each row execute function kazmax_touch_updated_at();
alter table channel_approval_cards enable row level security;
alter table channel_approval_cards force row level security;
create policy channel_approval_cards_tenant on channel_approval_cards using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

create function kazmax_guard_approval_card()
    returns trigger
    language plpgsql
    as $$
declare
    link_ok boolean;
    reason text;
    digest text;
    is_draft boolean;
begin
    if TG_OP = 'DELETE' then
        if OLD.status <> 'pending' and pg_trigger_depth() = 1 then
            raise exception 'a decided card cannot be deleted';
        end if;
        return OLD;
    end if;
    if TG_OP = 'UPDATE' then
        if OLD.draft_id is distinct from NEW.draft_id
           or OLD.draft_version is distinct from NEW.draft_version
           or OLD.member_id is distinct from NEW.member_id
           or OLD.link_id is distinct from NEW.link_id
           or OLD.approval_request_id is distinct from NEW.approval_request_id
           or OLD.shown_digest is distinct from NEW.shown_digest then
            raise exception 'the card cannot change';
        end if;
        if OLD.status <> 'pending' then
            if NEW.status is distinct from OLD.status then
                raise exception 'the card is already decided';
            end if;
            if OLD.expires_at is distinct from NEW.expires_at
               or OLD.decided_at is distinct from NEW.decided_at
               or OLD.channel is distinct from NEW.channel
               or OLD.channel_message_id is distinct from NEW.channel_message_id then
                raise exception 'a decided card cannot change';
            end if;
            return NEW;
        end if;
    end if;
    if NEW.status is distinct from 'accepted' and NEW.status is distinct from 'rejected' then
        return NEW;
    end if;
    if now() >= NEW.expires_at then
        raise exception 'the card has expired';
    end if;
    NEW.decided_at := now();
    select verified_at is not null and revoked_at is null into link_ok
    from channel_links
    where tenant_id = NEW.tenant_id and id = NEW.link_id and member_id = NEW.member_id;
    if not coalesce(link_ok, false) then
        raise exception 'the card is not from a linked member';
    end if;
    reason := kazmax_approval_block(NEW.tenant_id, NEW.member_id, NEW.approval_request_id);
    if reason is not null then
        raise exception '%', reason;
    end if;
    is_draft := kazmax_request_has_draft(NEW.tenant_id, NEW.approval_request_id);
    if is_draft then
        if kazmax_draft_version(NEW.tenant_id, NEW.draft_id) is distinct from NEW.draft_version then
            raise exception 'the card is void';
        end if;
    else
        digest := kazmax_request_digest(NEW.tenant_id, NEW.approval_request_id);
        if digest is null or digest = '' or digest is distinct from NEW.shown_digest then
            raise exception 'the card is void';
        end if;
    end if;
    if NEW.status = 'accepted' and exists (
        select 1 from channel_approval_cards
        where tenant_id = NEW.tenant_id
          and approval_request_id = NEW.approval_request_id
          and member_id = NEW.member_id
          and status = 'accepted'
          and id <> NEW.id
    ) then
        raise exception 'an approval is accepted once';
    end if;
    begin
        insert into approval_decisions (
            id, tenant_id, request_id, decided_by, decision,
            channel, channel_message_id, decided_at)
        values (
            gen_random_uuid(), NEW.tenant_id, NEW.approval_request_id, NEW.member_id,
            case when NEW.status = 'accepted' then 'approve' else 'reject' end,
            NEW.channel, NEW.channel_message_id, NEW.decided_at);
    exception when unique_violation then
        raise exception 'the member already decided';
    end;
    return NEW;
end;
$$;

create trigger channel_approval_cards_guard
    before insert or update or delete on channel_approval_cards
    for each row execute function kazmax_guard_approval_card();

-- A new draft version voids a card that showed the old one. Nothing is restored.
create function kazmax_void_approval_cards()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.current_version is distinct from OLD.current_version then
        update channel_approval_cards
            set status = 'void'
            where tenant_id = NEW.tenant_id
              and draft_id = NEW.id
              and status = 'pending'
              and draft_version is distinct from NEW.current_version;
    end if;
    return NEW;
end;
$$;

create trigger conv_drafts_void_approval_cards
    after update of current_version on conv_drafts
    for each row execute function kazmax_void_approval_cards();

-- A changed fingerprint voids a pending card for a subject that is not a draft.
-- Draft cards follow the version trigger.
create function kazmax_void_cards_on_digest()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.subject_digest is distinct from OLD.subject_digest then
        update channel_approval_cards
            set status = 'void'
            where tenant_id = NEW.tenant_id
              and approval_request_id = NEW.id
              and draft_id is null
              and status = 'pending';
    end if;
    return NEW;
end;
$$;

create trigger approval_requests_void_approval_cards
    after update of subject_digest on approval_requests
    for each row execute function kazmax_void_cards_on_digest();
