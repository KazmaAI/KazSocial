-- One approval card, bound to the draft version it showed, and the decision
-- read back from a component interaction. The governor owns the decision;
-- this table is the channel's record that the card and the answer agree.

create table discord_cards (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    chat_id text not null,
    draft_id text not null,
    draft_version text not null,
    external_id text not null default '',
    decision text not null default '',
    decided_by text not null default '',
    decided_at timestamptz,
    created_at timestamptz not null default now(),
    unique (tenant_id, id),
    check (decision in ('', 'approve', 'reject'))
);
alter table discord_cards enable row level security;
alter table discord_cards force row level security;
create policy discord_cards_tenant on discord_cards
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
