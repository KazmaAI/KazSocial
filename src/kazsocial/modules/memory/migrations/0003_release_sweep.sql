-- A released hold: what it kept in memory is cleared by the next run.

create trigger conv_interactions_sweep_memory
    after update of derived_swept_releases on conv_interactions
    for each row execute function kazsocial_memory_on_source_erased();

-- The opt-out's own clearing runs only when the tag is added, so it is done
-- again here for a person who had opted out while a hold kept their memory.
create function kazsocial_memory_sweep_opt_out()
    returns trigger
    language plpgsql
    as $$
begin
    if not ('never_reply' = any (NEW.tags))
       or kazsocial_legal_hold_keeps(NEW.tenant_id, 'audience_memory', NEW.subject_key_hash) then
        return NEW;
    end if;
    perform kazsocial_memory_drop(
        NEW.tenant_id,
        array(select id from memory_episodes
              where tenant_id = NEW.tenant_id and person_id = NEW.id
                and (provenance = 'private_message' or kind in ('dm_in', 'dm_out'))),
        array(select id from memory_facts
              where tenant_id = NEW.tenant_id and person_id = NEW.id
                and provenance = 'private_message'));
    perform kazsocial_memory_blank_summaries(NEW.tenant_id, NEW.id);
    return NEW;
end;
$$;

create trigger conv_people_sweep_memory
    after update of derived_swept_releases on conv_people
    for each row execute function kazsocial_memory_sweep_opt_out();
