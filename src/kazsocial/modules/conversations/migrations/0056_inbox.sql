-- 0054_inbox: what the staff's inbox keeps: when a conversation was read, and why
-- an item was escalated.

alter table conv_threads add column read_at timestamptz;
alter table conv_inbox_items add column escalation_reason text not null default '';

-- The reason may quote the person. It goes when their words are erased.
create function kazsocial_erase_escalation_reason()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_inbox_items set escalation_reason = ''
        where tenant_id = NEW.tenant_id and interaction_id = NEW.id and escalation_reason <> '';
    return NEW;
end;
$$;

create trigger conv_interactions_erase_escalation
    after update of source_erased_at, deleted_on_network_at on conv_interactions
    for each row when (NEW.source_erased_at is not null or NEW.deleted_on_network_at is not null)
    execute function kazsocial_erase_escalation_reason();
