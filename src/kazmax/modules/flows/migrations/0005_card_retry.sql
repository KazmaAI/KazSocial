-- 0005_card_retry: a card fault waits for a later attempt instead of sleeping.
--
-- The attempts and the next attempt time are stored on the run, so a poll or a
-- webhook never sleeps, a restart keeps the schedule, and one failing run does
-- not delay the others. The run ends only when its approval request expires
-- or is closed, never because a card fault outlived a few retries.

alter table flow_runs
    add column card_attempts integer not null default 0,
    add column card_next_attempt_at timestamptz,
    add column card_last_error text not null default '';

create index flow_runs_card_due_idx on flow_runs (tenant_id, card_next_attempt_at)
    where status = 'waiting_for_approval' and cards_sent_at is null;
