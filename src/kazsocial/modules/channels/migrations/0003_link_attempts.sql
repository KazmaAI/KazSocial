-- One-time link codes: when the code expires, and how many times a sender tried.

alter table channel_links add column code_expires_at timestamptz;

create table channel_link_attempts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    kind text not null,
    chat_user_id text not null,
    attempts integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, kind, chat_user_id)
);
create index channel_link_attempts_tenant_idx on channel_link_attempts (tenant_id, created_at);
create trigger channel_link_attempts_touch before update on channel_link_attempts
    for each row execute function kazsocial_touch_updated_at();
alter table channel_link_attempts enable row level security;
alter table channel_link_attempts force row level security;
create policy channel_link_attempts_tenant on channel_link_attempts using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
