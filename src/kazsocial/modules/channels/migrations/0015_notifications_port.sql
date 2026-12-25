-- 0015_notifications_port: the notification tables take the shape of the port.
-- Nothing was ever installed, so the columns the port does not have are dropped.

delete from notification_rules;
alter table notification_rules drop column event_type;
alter table notification_rules drop column target_kind;
alter table notification_rules drop column target_role_id;
alter table notification_rules drop column target_member_id;
alter table notification_rules drop column target_connection_id;
alter table notification_rules drop column channels;
alter table notification_rules drop column min_severity;
alter table notification_rules drop column language;
alter table notification_rules drop column respect_quiet_hours;
alter table notification_rules add column name text not null default '';
alter table notification_rules add column account_id uuid;
alter table notification_rules add column event_types text[] not null default '{}';
alter table notification_rules add column recipients jsonb not null default '[]';
alter table notification_rules add column media text[] not null default '{in_app}';
alter table notification_rules add column urgency text not null default 'normal'
    check (urgency in ('low', 'normal', 'high', 'critical'));
alter table notification_rules add column digest text not null default 'none'
    check (digest in ('none', 'hourly', 'daily', 'weekly'));
alter table notification_rules add column escalate_after_minutes integer not null default 0
    check (escalate_after_minutes >= 0);
alter table notification_rules add column escalate_to jsonb not null default '[]';

alter table notifications drop column channel;
alter table notifications drop constraint notifications_status_check;
alter table notifications add constraint notifications_status_check
    check (status in ('pending', 'held', 'in_digest', 'sent', 'failed', 'read'));
alter table notifications add column urgency text not null default 'normal'
    check (urgency in ('low', 'normal', 'high', 'critical'));
alter table notifications add column locale text not null default 'en' check (locale in ('en', 'ar'));
alter table notifications add column link text not null default '';
alter table notifications add column data jsonb not null default '{}';
alter table notifications add column digest text not null default 'none'
    check (digest in ('none', 'hourly', 'daily', 'weekly'));
alter table notifications add column dedupe_key text not null;
alter table notifications add column not_before timestamptz;
-- One notice for each member and event.
alter table notifications add unique (tenant_id, member_id, dedupe_key);

create table notification_preferences (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    member_id uuid not null,
    preferences jsonb not null default '{}',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, member_id),
    foreign key (tenant_id, member_id) references members (tenant_id, id) on delete cascade
);
create index notification_preferences_tenant_idx on notification_preferences (tenant_id, created_at);
create trigger notification_preferences_touch before update on notification_preferences
    for each row execute function kazsocial_touch_updated_at();
alter table notification_preferences enable row level security;
alter table notification_preferences force row level security;
create policy notification_preferences_tenant on notification_preferences using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
