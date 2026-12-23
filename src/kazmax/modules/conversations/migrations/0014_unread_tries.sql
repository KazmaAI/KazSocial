-- 0014_unread_tries: a try that could not tell costs no attempt.
--
-- attempts counts the tries that reached an answer and failed, and ends the
-- work at its limit. A try on which a read failed decided nothing, so it
-- leaves that count as it was. The growing wait between such tries has a
-- number of its own.

alter table conv_intake_work
    add column unread_tries integer not null default 0 check (unread_tries >= 0);
