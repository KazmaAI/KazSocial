-- The audience subjects and purposes whose consent is no longer in force, for
-- the module that keeps what it covered.

create function kazsocial_consent_withdrawn_subjects(p_tenant uuid)
    returns table (digest bytea, purpose text)
    language sql
    stable
    as $$
    select distinct c.subject_key_hash, c.purpose from consent_records c
    where c.tenant_id = p_tenant and c.subject_kind = 'audience_person'
      and not kazsocial_consent_in_force(p_tenant, c.subject_key_hash, c.purpose);
$$;
