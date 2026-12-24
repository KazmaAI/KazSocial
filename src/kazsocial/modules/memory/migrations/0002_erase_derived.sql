-- What 0001's network deletion does not reach: memory of a text whose right to
-- be kept ended, of a person who opted out of private messages or was removed,
-- and the notes, entities and summary vectors of a deleted person.

create function kazsocial_memory_drop(p_tenant uuid, p_episodes uuid[], p_facts uuid[])
    returns void
    language plpgsql
    as $$
begin
    delete from memory_vectors
        where tenant_id = p_tenant
          and ((owner_kind = 'episode' and owner_id = any (p_episodes))
               or (owner_kind = 'fact' and owner_id = any (p_facts)));
    delete from memory_facts where tenant_id = p_tenant and id = any (p_facts);
    delete from memory_episodes where tenant_id = p_tenant and id = any (p_episodes);
end;
$$;

create function kazsocial_memory_blank_summaries(p_tenant uuid, p_person uuid)
    returns void
    language plpgsql
    as $$
begin
    update memory_summaries set stale = true, body = ''
        where tenant_id = p_tenant and person_id = p_person;
    delete from memory_vectors
        where tenant_id = p_tenant and owner_kind = 'summary'
          and owner_id = any (array(
              select id from memory_summaries
              where tenant_id = p_tenant and body = ''));
end;
$$;

-- Everything remembered about one person.
create function kazsocial_memory_drop_person(p_tenant uuid, p_person uuid)
    returns void
    language plpgsql
    as $$
begin
    perform kazsocial_memory_drop(
        p_tenant,
        array(select id from memory_episodes
              where tenant_id = p_tenant and person_id = p_person),
        array(select id from memory_facts
              where tenant_id = p_tenant and person_id = p_person));
    perform kazsocial_memory_blank_summaries(p_tenant, p_person);
    delete from memory_vectors where tenant_id = p_tenant and person_id = p_person;
    delete from memory_vectors
        where tenant_id = p_tenant and owner_kind = 'entity'
          and owner_id = any (array(select id from memory_entities
                                    where tenant_id = p_tenant and person_id = p_person));
    delete from memory_entities where tenant_id = p_tenant and person_id = p_person;
    delete from audience_notes where tenant_id = p_tenant and person_id = p_person;
end;
$$;

create function kazsocial_memory_on_source_erased()
    returns trigger
    language plpgsql
    as $$
declare
    episodes uuid[];
    facts uuid[];
begin
    -- A network deletion is 0001's own trigger, which must still find the
    -- episodes to know whose summaries to blank.
    if NEW.deleted_on_network_at is not null or kazsocial_legal_hold_keeps(
            NEW.tenant_id, 'audience_memory',
            kazsocial_person_digest(NEW.tenant_id, NEW.person_id)) then
        return NEW;
    end if;
    episodes := array(
        select id from memory_episodes
        where tenant_id = NEW.tenant_id and account_id = NEW.account_id
          and source_id = NEW.external_id);
    facts := array(
        select id from memory_facts
        where tenant_id = NEW.tenant_id and account_id = NEW.account_id
          and (source_ref = NEW.external_id
               or (source_episode_id = any (episodes)
                   and (source_ref is null or source_ref = ''))));
    perform kazsocial_memory_drop(NEW.tenant_id, episodes, facts);
    perform kazsocial_memory_blank_summaries(NEW.tenant_id, NEW.person_id);
    return NEW;
end;
$$;

create trigger conv_interactions_erase_memory
    after update of source_erased_at on conv_interactions
    for each row when (OLD.source_erased_at is null and NEW.source_erased_at is not null)
    execute function kazsocial_memory_on_source_erased();

-- An opt-out from private messages: nothing remembered from them stays.
create function kazsocial_memory_on_opt_out()
    returns trigger
    language plpgsql
    as $$
begin
    if not ('never_reply' = any (NEW.tags))
       or (TG_OP = 'UPDATE' and 'never_reply' = any (OLD.tags))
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

create trigger conv_people_opt_out_memory
    after insert or update of tags on conv_people
    for each row execute function kazsocial_memory_on_opt_out();

create function kazsocial_memory_on_person_network_deletion()
    returns trigger
    language plpgsql
    as $$
declare
    person uuid;
begin
    if TG_OP = 'UPDATE' and (NEW.lifted_at is not null or OLD.lifted_at is null) then
        return NEW;
    end if;
    -- 0001 blanked summary bodies. Their vectors hold the same words.
    delete from memory_vectors
        where tenant_id = NEW.tenant_id and owner_kind = 'summary'
          and owner_id = any (array(
              select id from memory_summaries
              where tenant_id = NEW.tenant_id and body = ''));
    if NEW.subject <> 'person' then
        return NEW;
    end if;
    person := kazsocial_person_by_external(NEW.tenant_id, NEW.account_id, NEW.external_id);
    if person is not null then
        perform kazsocial_memory_drop_person(NEW.tenant_id, person);
    end if;
    return NEW;
end;
$$;

create trigger conv_network_deletions_memory_person
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_memory_on_person_network_deletion();

create function kazsocial_memory_before_person_delete()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_memory_drop_person(OLD.tenant_id, OLD.id);
    return OLD;
end;
$$;

create trigger conv_people_delete_memory
    before delete on conv_people
    for each row execute function kazsocial_memory_before_person_delete();
