-- A connection is not active until it has a webhook secret. An empty secret
-- must not become the default that accepts a forged update.

alter table channel_connections alter column status set default 'disabled';

alter table channel_connections add constraint channel_connections_secret_to_activate
    check (status <> 'active' or signing_secret_ref_id is not null);
