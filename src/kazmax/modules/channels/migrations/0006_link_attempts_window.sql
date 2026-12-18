-- 0006_link_attempts_window: a linking attempt counts for a while, not forever.

alter table channel_link_attempts add column window_started_at timestamptz not null default now();
