-- Two different removals. A network's own deletion is the platform's floor and
-- ignores holds. A staff or job removal of a person's row or an interaction's
-- row is refused while a hold in force covers what would go with it.

alter table conv_drafts drop constraint conv_drafts_source_erased_cause_check;
alter table conv_drafts add constraint conv_drafts_source_erased_cause_check
    check (source_erased_cause in ('deleted', 'removed', 'expired', 'opt_out'));

create function kazsocial_hold_over_removal(p_tenant uuid, p_subject bytea)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from unnest(array[
            'network_content', 'published', 'private_messages', 'drafts', 'audience_memory',
            'approvals', 'chat_messages', 'agent_traces', 'flows']) as class
        where kazsocial_legal_hold_keeps(p_tenant, class, p_subject));
$$;

-- A row its network already deleted holds no words a hold could still keep.
create function kazsocial_refuse_held_person_removal()
    returns trigger
    language plpgsql
    as $$
begin
    if OLD.deleted_on_network_at is null
            and kazsocial_hold_over_removal(OLD.tenant_id, OLD.subject_key_hash) then
        raise exception 'a legal hold is in force, so this record cannot be removed. يوجد تحفّظ قانوني ساري، فلا يمكن حذف هذا السجل.';
    end if;
    return OLD;
end;
$$;

create trigger conv_people_aa_legal_hold
    before delete on conv_people
    for each row execute function kazsocial_refuse_held_person_removal();

create function kazsocial_refuse_held_interaction_removal()
    returns trigger
    language plpgsql
    as $$
begin
    if OLD.deleted_on_network_at is null and kazsocial_hold_over_removal(
            OLD.tenant_id, kazsocial_person_digest(OLD.tenant_id, OLD.person_id)) then
        raise exception 'a legal hold is in force, so this record cannot be removed. يوجد تحفّظ قانوني ساري، فلا يمكن حذف هذا السجل.';
    end if;
    return OLD;
end;
$$;

create trigger conv_interactions_aa_legal_hold
    before delete on conv_interactions
    for each row execute function kazsocial_refuse_held_interaction_removal();

-- A removal that got this far is under no hold. Its cause is its own, so that
-- no later step mistakes it for the network's deletion.
create or replace function kazsocial_erase_before_interaction_delete()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_erase_drafts(OLD.tenant_id, OLD.id, 'removed');
    return OLD;
end;
$$;

create or replace function kazsocial_erase_before_person_delete()
    returns trigger
    language plpgsql
    as $$
declare
    item uuid;
begin
    for item in select id from conv_interactions
            where tenant_id = OLD.tenant_id and person_id = OLD.id loop
        perform kazsocial_erase_derived(OLD.tenant_id, item, 'removed');
    end loop;
    return OLD;
end;
$$;
