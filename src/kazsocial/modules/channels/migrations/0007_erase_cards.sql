-- A draft whose source is gone: its approval is closed, its cards cannot be
-- pressed, and the card text is not kept. A claimed or executed request stays
-- as it is, as proof. The cards, the digests and the decisions stay.

create function kazsocial_erase_draft_cards()
    returns trigger
    language plpgsql
    as $$
declare
    requests uuid[];
    keep boolean;
begin
    if NEW.source_erased_at is null then
        return NEW;
    end if;
    with touched as (
        update approval_requests
            set status = case when status in ('pending', 'escalated', 'approved')
                               and executed_at is null and claimed_at is null
                              then 'cancelled' else status end
            where tenant_id = NEW.tenant_id and draft_id = NEW.id
            returning id
    )
    select array_agg(id) into requests from touched;
    update channel_approval_cards set status = 'expired'
        where tenant_id = NEW.tenant_id and draft_id = NEW.id and status = 'pending';
    if requests is null then
        return NEW;
    end if;
    keep := NEW.source_erased_cause <> 'deleted' and kazsocial_legal_hold_keeps(
        NEW.tenant_id, 'chat_messages', kazsocial_draft_subject_digest(NEW.tenant_id, NEW.id));
    if not keep then
        update channel_messages set body = null
            where tenant_id = NEW.tenant_id and approval_request_id = any (requests)
              and body is not null;
    end if;
    keep := NEW.source_erased_cause <> 'deleted' and kazsocial_legal_hold_keeps(
        NEW.tenant_id, 'approvals', kazsocial_draft_subject_digest(NEW.tenant_id, NEW.id));
    if not keep then
        update draft_comments set body = ''
            where tenant_id = NEW.tenant_id and request_id = any (requests) and body <> '';
    end if;
    return NEW;
end;
$$;

create trigger conv_drafts_erase_cards
    after update of source_erased_at on conv_drafts
    for each row execute function kazsocial_erase_draft_cards();

-- An escalation about a gone interaction keeps its facts, not its wording.
create function kazsocial_erase_escalation_text()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.deleted_on_network_at is null and kazsocial_legal_hold_keeps(
            NEW.tenant_id, 'approvals', kazsocial_person_digest(NEW.tenant_id, NEW.person_id)) then
        return NEW;
    end if;
    update escalations set reason = '', resolution = ''
        where tenant_id = NEW.tenant_id and interaction_id = NEW.id;
    return NEW;
end;
$$;

create trigger conv_interactions_erase_escalations
    after update of source_erased_at on conv_interactions
    for each row when (OLD.source_erased_at is null and NEW.source_erased_at is not null)
    execute function kazsocial_erase_escalation_text();
