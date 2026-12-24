-- 0009_connection_fields: every declared field of a chat connection is stored.
-- The adapter's own option id (not only the kind), its settings, its routing
-- flags (the safe defaults for rows that named none) and its other secret
-- references. A reference is a secret:// uri; the secret itself is never here.

alter table channel_connections
    add column adapter text,
    add column settings jsonb not null default '{}'::jsonb,
    add column mention_gated boolean not null default true,
    add column groups_allowed boolean not null default false,
    add column linked_only boolean not null default true,
    add column default_locale text not null default 'en'
        check (default_locale in ('en', 'ar')),
    add column extra_secret_refs jsonb not null default '{}'::jsonb;

-- Before this migration the kind was the adapter's name: keep that reading.
update channel_connections set adapter = kind where adapter is null;

alter table channel_connections alter column adapter set not null;
