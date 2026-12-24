-- Staff chat, and the vault reference for the signing secret. There is no
-- interaction, no private kind and no deletion trigger: a staff channel is
-- not a public network. The secret itself is never a column.

create table slack_chats (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    body text not null default '',
    unique (tenant_id, id)
);
alter table slack_chats enable row level security;
alter table slack_chats force row level security;
create policy slack_chats_tenant on slack_chats
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create table slack_installs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    signing_secret_ref text not null default '',
    unique (tenant_id, id),
    constraint slack_installs_secret_ref check (
        signing_secret_ref = ''
        or (
            signing_secret_ref like 'secret://%'
            and length(signing_secret_ref) > length('secret://')
            and signing_secret_ref !~ '[[:space:]]'
        )
    )
);
alter table slack_installs enable row level security;
alter table slack_installs force row level security;
create policy slack_installs_tenant on slack_installs
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
