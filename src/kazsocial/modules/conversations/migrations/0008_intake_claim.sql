-- A claim is held by one worker, under a token and until an expiry.
-- Only the holder of the token renews, completes or gives the work back.
-- An expired claim can be taken by another worker, and the old holder's
-- token then matches nothing. A failure is retried after an increasing
-- delay, a bounded number of times, and then stays as 'failed' with the
-- last error, which an administrator can read.

alter table conv_intake_work
    add column claim_token uuid,
    add column claim_expires_at timestamptz,
    add column attempts integer not null default 0,
    add column next_attempt_at timestamptz,
    add column last_error text;

alter table conv_intake_work drop constraint conv_intake_work_status_check;
alter table conv_intake_work add constraint conv_intake_work_status_check
    check (status in ('pending', 'claimed', 'done', 'failed'));

create index conv_intake_work_due_idx on conv_intake_work (tenant_id, next_attempt_at)
    where status = 'pending';
create index conv_intake_work_account_due_idx
    on conv_intake_work (tenant_id, account_id, next_attempt_at)
    where status = 'pending';
