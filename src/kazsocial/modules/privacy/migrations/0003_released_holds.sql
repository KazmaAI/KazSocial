-- How many of an organisation's holds have been released. A module that kept
-- text for a hold compares this with what it last saw, to clear the text once
-- the hold is gone. A count does not depend on whose clock released it.

create function kazsocial_released_hold_count(p_tenant uuid)
    returns integer
    language sql
    stable
    as $$
    select count(*)::integer from legal_holds
    where tenant_id = p_tenant and released_at is not null;
$$;
