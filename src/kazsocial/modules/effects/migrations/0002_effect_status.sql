-- 0002_effect_status: the status of one journal row, for the module that sent it.
--
-- The sender asks whether a key was already journaled. It does not read the
-- table itself.

create function kazsocial_effect_status(p_tenant uuid, p_key text)
    returns text
    language sql
    stable
    as $$
    select status from effect_journal
    where tenant_id = p_tenant and idempotency_key = p_key;
$$;
