-- 0018_channels_notifications: Channels and notifications: chat-app connections, linked members,
-- messages, the delivery outbox, notification rules and notifications.

-- A bot or app per tenant; its tokens are vault references.
create table channel_connections (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    kind text not null check (kind in ('telegram', 'discord', 'slack', 'whatsapp', 'teams', 'email', 'web')),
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

-- Messages in and out of chat apps.
-- approval_request_id keeps no foreign key while channels is legacy: approval_requests belongs to
-- the governor module, whose tables are created after the legacy ones. Channels takes the
-- reference back when it becomes a module (step 6, docs/08-modules.md).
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
    foreign key (tenant_id, effect_id) references effect_journal (tenant_id, id) on delete set null (effect_id)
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
