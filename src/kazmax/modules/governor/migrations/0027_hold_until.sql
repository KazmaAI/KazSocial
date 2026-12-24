-- 0027_hold_until: until when a held action waits, kept with the decision for the audit.

alter table governor_decisions add column not_before timestamptz;
