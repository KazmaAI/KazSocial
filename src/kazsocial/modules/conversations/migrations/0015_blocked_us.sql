-- 0015_blocked_us: a person who blocked the account.
--
-- block_changed_at is the platform's time of the newest block or unblock, so
-- that events arriving out of order leave the newer answer.

alter table conv_people
    add column blocked_us boolean not null default false,
    add column block_changed_at timestamptz;
