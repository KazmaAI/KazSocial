-- 0038_inlet: a message that cannot be read, and the ids of a message's edits.
--
-- An unreadable message is on record with no words, so that staff see it came.
-- A platform that gives each edit an id of its own may delete the edit by that
-- id: the id is kept, so that the deletion reaches the message. Ids only.

alter table conv_interactions add column unreadable boolean not null default false;
alter table conv_interactions add constraint conv_interactions_unreadable_text
    check (not unreadable or text = '');

create table conv_edit_ids (
    id uuid primary key default gen_random_uuid(),
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    edit_external_id text not null,
    external_id text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, account_id, edit_external_id, external_id),
    unique (tenant_id, id),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index conv_edit_ids_tenant_idx on conv_edit_ids (tenant_id, created_at);
create trigger conv_edit_ids_touch before update on conv_edit_ids
    for each row execute function kazsocial_touch_updated_at();
alter table conv_edit_ids enable row level security;
alter table conv_edit_ids force row level security;
create policy conv_edit_ids_tenant on conv_edit_ids using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- For the module that sends: whether the account waits for a new sign-in.
create function kazsocial_needs_sign_in(p_tenant uuid, p_account uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (select 1 from conv_accounts
        where tenant_id = p_tenant and id = p_account and status = 'needs_reauth')
$$;
