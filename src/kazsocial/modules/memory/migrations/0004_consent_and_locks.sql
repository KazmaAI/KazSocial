-- Consent decides what memory may keep and use, a withdrawal erases, and a
-- write never runs beside an erasure.

alter table audience_notes add column restricted boolean not null default false;
alter table memory_episodes add column restricted boolean not null default false;
alter table memory_summaries add column restricted boolean not null default false;

-- One lock per organisation: writers share it, an erasure holds it alone. A
-- writer takes it before its checks, so the checks see every committed erasure.
create function kazsocial_memory_write_lock(p_tenant uuid)
    returns void
    language sql
    as $$
    select pg_advisory_xact_lock_shared(hashtextextended('kazsocial.memory:' || p_tenant::text, 0));
$$;

create function kazsocial_memory_erase_lock(p_tenant uuid)
    returns void
    language sql
    as $$
    select pg_advisory_xact_lock(hashtextextended('kazsocial.memory:' || p_tenant::text, 0));
$$;

-- Whether a person's memory may be kept or used. Private words need their own
-- consent too. A forgotten person stays forgotten.
create function kazsocial_memory_may_use(
    p_tenant uuid, p_person uuid, p_private boolean, p_said_at timestamptz default null)
    returns boolean
    language sql
    stable
    as $$
    select kazsocial_person_account(p_tenant, p_person) is not null
    and kazsocial_consent_in_force(
        p_tenant, kazsocial_person_digest(p_tenant, p_person), 'audience_memory', p_said_at)
    and (not p_private or (
        not kazsocial_person_opted_out(p_tenant, p_person)
        and kazsocial_consent_in_force(
            p_tenant, kazsocial_person_digest(p_tenant, p_person), 'store_private_text',
            p_said_at)))
    and not exists (
        select 1 from forget_ledger f
        where f.tenant_id = p_tenant and f.subject_kind = 'audience_person'
          and (f.person_id = p_person
               or f.subject_hash = kazsocial_person_digest(p_tenant, p_person)));
$$;

-- Erases what a consent no longer covers. A legal hold keeps the rows; no read
-- returns them without the consent.
create function kazsocial_memory_withdrawn(p_tenant uuid, p_digest bytea, p_purpose text)
    returns void
    language plpgsql
    as $$
declare
    person uuid;
    accounts uuid[];
begin
    if p_digest is null or p_purpose not in ('audience_memory', 'store_private_text')
       or kazsocial_consent_in_force(p_tenant, p_digest, p_purpose)
       or kazsocial_legal_hold_keeps(p_tenant, 'audience_memory', p_digest) then
        return;
    end if;
    perform kazsocial_memory_erase_lock(p_tenant);
    for person in select kazsocial_people_by_digest(p_tenant, p_digest) loop
        accounts := array(
            select account_id from memory_episodes where tenant_id = p_tenant and person_id = person
            union
            select account_id from memory_facts where tenant_id = p_tenant and person_id = person);
        if p_purpose = 'audience_memory' then
            perform kazsocial_memory_drop_person(p_tenant, person);
        else
            perform kazsocial_memory_drop(
                p_tenant,
                array(select id from memory_episodes
                      where tenant_id = p_tenant and person_id = person
                        and (provenance = 'private_message' or kind in ('dm_in', 'dm_out'))),
                array(select id from memory_facts
                      where tenant_id = p_tenant and person_id = person
                        and provenance = 'private_message'));
            perform kazsocial_memory_blank_summaries(p_tenant, person);
        end if;
        update memory_summaries set stale = true, body = ''
            where tenant_id = p_tenant and person_id is null and account_id = any (accounts);
    end loop;
end;
$$;

create function kazsocial_memory_on_consent()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP <> 'INSERT' and OLD.subject_kind = 'audience_person'
       and (TG_OP = 'DELETE' or not NEW.granted or NEW.withdrawn_at is not null
            or NEW.purpose <> OLD.purpose or NEW.subject_kind <> OLD.subject_kind
            or NEW.subject_key_hash <> OLD.subject_key_hash) then
        perform kazsocial_memory_withdrawn(OLD.tenant_id, OLD.subject_key_hash, OLD.purpose);
    end if;
    if TG_OP <> 'DELETE' and NEW.subject_kind = 'audience_person'
       and (not NEW.granted or NEW.withdrawn_at is not null) then
        perform kazsocial_memory_withdrawn(NEW.tenant_id, NEW.subject_key_hash, NEW.purpose);
    end if;
    return null;
end;
$$;

-- At commit, so a key rotation that moves people and consents together erases nothing.
create constraint trigger consent_records_memory
    after insert or update or delete on consent_records
    deferrable initially deferred
    for each row execute function kazsocial_memory_on_consent();

-- What a hold kept after a withdrawal goes on the run after its release.
create function kazsocial_memory_sweep_withdrawn()
    returns trigger
    language plpgsql
    as $$
declare
    purpose text;
begin
    foreach purpose in array array['audience_memory', 'store_private_text'] loop
        if kazsocial_consent_recorded(NEW.tenant_id, NEW.subject_key_hash, purpose) then
            perform kazsocial_memory_withdrawn(NEW.tenant_id, NEW.subject_key_hash, purpose);
        end if;
    end loop;
    return NEW;
end;
$$;

create trigger conv_people_sweep_memory_consent
    after update of derived_swept_releases on conv_people
    for each row execute function kazsocial_memory_sweep_withdrawn();

-- The erasures other modules start take the same lock before they change anything.
create function kazsocial_memory_lock_before_erasure()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP = 'DELETE' then
        perform kazsocial_memory_erase_lock(OLD.tenant_id);
        return OLD;
    end if;
    perform kazsocial_memory_erase_lock(NEW.tenant_id);
    return NEW;
end;
$$;

create trigger conv_network_deletions_aa_memory_lock
    before insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_memory_lock_before_erasure();

create trigger conv_people_aa_memory_lock
    before delete on conv_people
    for each row execute function kazsocial_memory_lock_before_erasure();

create trigger conv_people_aa_memory_lock_tags
    before update of tags on conv_people
    for each row when (OLD.tags is distinct from NEW.tags)
    execute function kazsocial_memory_lock_before_erasure();

create trigger conv_interactions_aa_memory_lock
    before update of source_erased_at on conv_interactions
    for each row when (OLD.source_erased_at is distinct from NEW.source_erased_at)
    execute function kazsocial_memory_lock_before_erasure();
