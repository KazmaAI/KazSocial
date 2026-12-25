-- 0072_escalation_after_erasure: an escalation reason may quote the person, so none
-- outlives their words.
--
-- 0056 blanked a reason that was there when the words were erased. A reason written
-- afterwards stayed, through the deletion of the person too: the mark was already
-- set, or nothing changed it again. Now such a reason is blanked as it is written.
-- The erasure also no longer looks for a reason before it takes the item: an
-- escalation not yet committed was invisible to it. Now it waits for that row.

create or replace function kazsocial_erase_escalation_reason()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_inbox_items set escalation_reason = ''
        where tenant_id = NEW.tenant_id and interaction_id = NEW.id;
    return NEW;
end;
$$;

create function kazsocial_refuse_late_reason()
    returns trigger
    language plpgsql
    as $$
begin
    if exists (select 1 from conv_interactions
            where tenant_id = NEW.tenant_id and id = NEW.interaction_id
              and (source_erased_at is not null or deleted_on_network_at is not null)) then
        NEW.escalation_reason := '';
    end if;
    return NEW;
end;
$$;

create trigger conv_inbox_items_late_reason
    before insert or update of escalation_reason on conv_inbox_items
    for each row when (NEW.escalation_reason <> '')
    execute function kazsocial_refuse_late_reason();

-- Reasons already written after an erasure go now.
update conv_inbox_items n set escalation_reason = ''
    from conv_interactions i
    where i.tenant_id = n.tenant_id and i.id = n.interaction_id and n.escalation_reason <> ''
      and (i.source_erased_at is not null or i.deleted_on_network_at is not null);
