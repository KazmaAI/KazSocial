-- A withdrawal is kept also when the erasure that follows it fails: every read
-- asks the consent, and the repair pass erases what was left.

create or replace function kazsocial_memory_on_consent()
    returns trigger
    language plpgsql
    as $$
begin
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
    exception when others or query_canceled then
        raise warning 'A withdrawn consent was kept; its erasure waits for the repair pass (%).',
            sqlstate;
    end;
    return null;
end;
$$;

create function kazsocial_memory_sweep_consent(p_tenant uuid)
    returns void
    language plpgsql
    as $$
declare
    item record;
begin
    for item in select digest, purpose from kazsocial_consent_withdrawn_subjects(p_tenant) loop
        perform kazsocial_memory_withdrawn(p_tenant, item.digest, item.purpose);
    end loop;
end;
$$;
