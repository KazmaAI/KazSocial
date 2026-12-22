-- 0016_unread_decision: a deny because a read failed is not a no.
--
-- The check still refuses, so nothing is sent on the strength of it. The flag
-- keeps the two apart in the log: an unread deny ends no work.

alter table governor_decisions add column unread boolean not null default false;
