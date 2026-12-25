-- What audience memory may ask about a person without reading these tables.

-- The connected account of a person whose data may be used. Null when the
-- person is unknown, deleted on the network, restricted, or the account is closed.
create function kazsocial_person_account(p_tenant uuid, p_person uuid)
    returns uuid
    language sql
    stable
    as $$
    select p.account_id from conv_people p
    where p.tenant_id = p_tenant and p.id = p_person
      and p.deleted_on_network_at is null
      and not p.restricted
      and not kazsocial_account_closed(p.tenant_id, p.account_id)
      and not exists (
          select 1 from conv_network_deletions d
          where d.tenant_id = p.tenant_id and d.account_id = p.account_id
            and d.subject = 'person' and d.external_id = p.external_user_id
            and d.lifted_at is null);
$$;

create function kazsocial_person_opted_out(p_tenant uuid, p_person uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_people
        where tenant_id = p_tenant and id = p_person and 'never_reply' = any (tags));
$$;

-- Whether a piece of network content is gone: deleted there, or its words erased here.
create function kazsocial_content_gone(p_tenant uuid, p_account uuid, p_external text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_network_deletions
        where tenant_id = p_tenant and account_id = p_account and subject = 'content'
          and external_id = p_external and lifted_at is null)
    or exists (
        select 1 from conv_interactions
        where tenant_id = p_tenant and account_id = p_account and external_id = p_external
          and (deleted_on_network_at is not null or source_erased_at is not null));
$$;

create function kazsocial_people_by_digest(p_tenant uuid, p_digest bytea)
    returns setof uuid
    language sql
    stable
    as $$
    select id from conv_people
    where tenant_id = p_tenant and subject_key_hash = p_digest;
$$;

create function kazsocial_people_by_external(p_tenant uuid, p_external text)
    returns table (person_id uuid, network text)
    language sql
    stable
    as $$
    select id, conv_people.network from conv_people
    where tenant_id = p_tenant and external_user_id = p_external;
$$;

-- The same people, found by the digest a forget ledger holds of their network id.
create function kazsocial_people_by_external_digest(p_tenant uuid, p_digests bytea[])
    returns setof uuid
    language sql
    stable
    as $$
    select id from conv_people
    where tenant_id = p_tenant
      and sha256(convert_to(p_tenant::text || ':network_person:' || external_user_id, 'UTF8'))
          = any (p_digests);
$$;
