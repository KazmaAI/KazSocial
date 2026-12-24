-- 0018_profile_read_lock: a reader of one organisation's profile takes the
-- profile lock shared, before it reads. A profile change (add, remove, apply,
-- a choice: 0011) takes the same lock exclusively. So a removal either
-- commits before the read or waits for the reader's transaction: it can never
-- commit between the read and the write that follows it.
-- Shared, so many readers run together; only a change waits for them.
-- A reader never holds it across a network call: it is taken inside the
-- database transaction that reads and writes.

create function kazsocial_profile_read_lock(p_tenant uuid)
    returns void
    language plpgsql
    as $$
begin
    perform pg_advisory_xact_lock_shared(
        hashtextextended('kazsocial-profile-' || p_tenant::text, 0));
end;
$$;
