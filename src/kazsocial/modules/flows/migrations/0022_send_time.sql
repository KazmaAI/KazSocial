-- 0022_send_time: a waiting reply may name the time it must not leave before.
-- send_reached_at: the first time the run was found due, so that a later hold is
-- not read as the worker having been down.
alter table flow_runs add column send_at timestamptz;
alter table flow_runs add column send_reached_at timestamptz;
