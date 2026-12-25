-- How many actions of an organisation have an outcome nobody knows.
create function kazsocial_unknown_effects(p_tenant uuid) returns bigint
    language sql stable
    as $$
    select count(*) from effect_journal where tenant_id = p_tenant and status = 'unknown'
$$;
