-- 0014_outbox: what a send needs to be leased, matched to a receipt and reported.
-- The words in payload are emptied when a send ends.

alter table channel_outbox add column member_id uuid;
alter table channel_outbox add column external_id text;
alter table channel_outbox add column detail text;
alter table channel_outbox add column claimed_until timestamptz;
alter table channel_outbox add foreign key (tenant_id, member_id)
    references members (tenant_id, id) on delete cascade;
alter table channel_outbox drop constraint channel_outbox_status_check;
alter table channel_outbox add constraint channel_outbox_status_check
    check (status in ('pending', 'sending', 'sent', 'delivered', 'read', 'failed', 'unknown'));
