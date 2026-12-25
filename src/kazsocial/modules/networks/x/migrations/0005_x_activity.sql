-- 0005_x_activity: X Activity subscriptions. One webhook row per app, and one row
-- per subscription delivered to it, so a webhook id is no longer unique by itself.

alter table x_webhook_subscriptions
    add column mode text not null default 'x_activity'
        check (mode in ('polling', 'filtered_stream', 'account_activity', 'x_activity', 'stream_webhook')),
    add column activity_subscription_id text,
    drop constraint x_webhook_subscriptions_tenant_id_x_app_id_webhook_id_key;

create unique index x_webhook_subscriptions_one_idx on x_webhook_subscriptions
    (tenant_id, x_app_id, webhook_id, coalesce(activity_subscription_id, ''));
