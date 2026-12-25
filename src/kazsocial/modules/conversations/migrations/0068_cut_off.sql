-- 0068_cut_off: how many holders of this work ended without giving it back.
-- A claim counts it before the work starts, so a message that ends the process
-- each time it is read is known, and goes to a person.
alter table conv_intake_work add column cut_off integer not null default 0;
