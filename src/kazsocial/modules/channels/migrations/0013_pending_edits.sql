-- 0013_pending_edits: a member asked to edit the draft on a card, and the desk
-- waits for the words. No words are stored here.

create table channel_pending_edits (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    card_id uuid not null,
    link_id uuid not null,
    member_id uuid not null,
    approval_request_id uuid not null,
    draft_id uuid not null,
    draft_version integer not null,
    chat_id text not null,
    expires_at timestamptz not null,
    used_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    foreign key (tenant_id, card_id) references channel_approval_cards (tenant_id, id) on delete cascade,
    foreign key (tenant_id, link_id, member_id) references channel_links (tenant_id, id, member_id) on delete cascade
);
create unique index channel_pending_edits_open_idx on channel_pending_edits (tenant_id, link_id) where used_at is null;
create index channel_pending_edits_card_idx on channel_pending_edits (tenant_id, card_id);
create trigger channel_pending_edits_touch before update on channel_pending_edits
    for each row execute function kazsocial_touch_updated_at();
alter table channel_pending_edits enable row level security;
alter table channel_pending_edits force row level security;
create policy channel_pending_edits_tenant on channel_pending_edits using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
