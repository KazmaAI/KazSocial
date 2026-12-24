-- Does a legal hold keep this data from being erased?
--
-- A hold in force covers a data class, one audience person, or (naming
-- neither) everything. The organisation may say, per data class, that
-- deletion wins over a hold. A network's own deletion does not ask this
-- function: the platform's rule is a floor.

create function kazsocial_legal_hold_keeps(p_tenant uuid, p_class text, p_subject bytea)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from legal_holds h
        where h.tenant_id = p_tenant
          and h.released_at is null
          and (p_class = any (h.data_classes)
               or (h.subject_kind = 'audience_person' and h.subject_key_hash = p_subject)
               or (cardinality(h.data_classes) = 0 and h.subject_kind is null
                   and h.subject_key_hash is null)))
    and not exists (
        select 1 from retention_policies r
        where r.tenant_id = p_tenant
          and r.data_class = p_class
          and r.precedence = 'deletion_wins');
$$;
