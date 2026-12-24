-- 0047_platform_facts: what a platform said and has to be acted on outlives the send.
--
-- consent_withdrawn: for one sign-in of an account (its connected_at).
-- message_gone: for one message of an account (its external id).
-- Written in the same transaction as the publication's note, when there is one.
-- A row goes when it has been acted on. Until then the scheduled upkeep acts
-- on it, whatever became of the publication, its detail or the journal.
create table conv_platform_facts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    kind text not null check (kind in ('consent_withdrawn', 'message_gone')),
    external_id text not null default '',
    connected_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade,
    check (kind <> 'consent_withdrawn' or connected_at is not null)
);
create unique index conv_platform_facts_once
    on conv_platform_facts (tenant_id, account_id, kind, external_id);
create trigger conv_platform_facts_touch before update on conv_platform_facts
    for each row execute function kazsocial_touch_updated_at();
alter table conv_platform_facts enable row level security;
alter table conv_platform_facts force row level security;
create policy conv_platform_facts_tenant on conv_platform_facts using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The sign-in a read of the platform was made under.
alter table conv_intake_cursors add column signed_in_at timestamptz;

-- The search through every refused publication is replaced by the table above.
drop function kazsocial_gone_not_cleared(uuid, text);
drop index conv_publications_failed_idx;
