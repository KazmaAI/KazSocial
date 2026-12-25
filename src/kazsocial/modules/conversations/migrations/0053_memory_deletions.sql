-- Whether a network took back a deletion after it was recorded. p_digest is
-- sha256 of '<tenant>:network_post:<id>' or '<tenant>:network_person:<id>'.

create function kazsocial_network_deletion_lifted(
    p_tenant uuid, p_subject text, p_digest bytea, p_since timestamptz)
    returns boolean
    language sql
    stable
    as $$
    with found as (
        select lifted_at from conv_network_deletions
        where tenant_id = p_tenant and subject = p_subject
          and sha256(convert_to(
                  p_tenant::text || ':network_'
                  || case p_subject when 'content' then 'post' else 'person' end
                  || ':' || external_id, 'UTF8')) = p_digest)
    select exists (select 1 from found where lifted_at >= p_since)
       and not exists (select 1 from found where lifted_at is null);
$$;
