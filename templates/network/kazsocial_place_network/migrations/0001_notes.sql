-- Notes this network stores. A deletion on the network clears the text.

create table place_notes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    external_id text not null,
    body text not null default '',
    cleared_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id),
    unique (tenant_id, id)
);
create trigger place_notes_touch before update on place_notes
    for each row execute function kazsocial_touch_updated_at();
alter table place_notes enable row level security;
alter table place_notes force row level security;
create policy place_notes_tenant on place_notes
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

insert into conv_private_kinds (id, kind)
    values ('00000000-0000-7000-8000-00000000f101', 'place.private_note');

-- One call gives the notes their triggers: the text is cleared when the message
-- is deleted or its author is erased, and a late write is refused.
select kazsocial_keep_copy('place_notes', array['body']);
