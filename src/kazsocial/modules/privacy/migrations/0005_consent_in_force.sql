-- Whether one audience person's consent for a purpose is in force now.
-- The newest record decides, and on a tie a refusal does. p_said_at is when
-- the words to be kept were said: words said before the last withdrawal are
-- never kept, also after consent is given again.
create function kazsocial_consent_in_force(
    p_tenant uuid, p_digest bytea, p_purpose text, p_said_at timestamptz default null)
    returns boolean
    language sql
    stable
    as $$
    select p_digest is not null
    and coalesce((
        select c.granted and c.withdrawn_at is null from consent_records c
        where c.tenant_id = p_tenant and c.subject_kind = 'audience_person'
          and c.subject_key_hash = p_digest and c.purpose = p_purpose
        order by c.recorded_at desc, (c.granted and c.withdrawn_at is null) asc
        limit 1), false)
    and (p_said_at is null or p_said_at > coalesce((
        select max(coalesce(c.withdrawn_at, c.recorded_at)) from consent_records c
        where c.tenant_id = p_tenant and c.subject_kind = 'audience_person'
          and c.subject_key_hash = p_digest and c.purpose = p_purpose
          and (not c.granted or c.withdrawn_at is not null)), '-infinity'::timestamptz));
$$;

create function kazsocial_consent_recorded(p_tenant uuid, p_digest bytea, p_purpose text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from consent_records
        where tenant_id = p_tenant and subject_kind = 'audience_person'
          and subject_key_hash = p_digest and purpose = p_purpose);
$$;
