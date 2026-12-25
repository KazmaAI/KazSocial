-- Notes this network stores. A deletion on the network clears the text.

create table mastodon_notes (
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
create trigger mastodon_notes_touch before update on mastodon_notes
    for each row execute function kazsocial_touch_updated_at();
alter table mastodon_notes enable row level security;
alter table mastodon_notes force row level security;
create policy mastodon_notes_tenant on mastodon_notes
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

insert into conv_private_kinds (id, kind)
    values ('67884e58-a800-452e-a4d5-b8700813a90d', 'mastodon.direct');
insert into conv_private_kinds (id, kind)
    values ('42bf1585-6b2c-4efb-ba7c-6b3ecb110c61', 'mastodon.followers_only');

-- One call gives the notes their triggers: the text is cleared when the message
-- is deleted or its author is erased, and a late write is refused.
select kazsocial_keep_copy('mastodon_notes', array['body']);
