-- An erasure on request marks messages as a network's deletion does, but a hold still keeps an
-- escalation's wording.

create or replace function kazsocial_erase_escalation_text()
    returns trigger
    language plpgsql
    as $$
begin
    if (NEW.deleted_on_network_at is null
            or current_setting('kazsocial.erasure_cause', true) = 'requested')
       and kazsocial_legal_hold_keeps(
            NEW.tenant_id, 'approvals', kazsocial_person_digest(NEW.tenant_id, NEW.person_id)) then
        return NEW;
    end if;
    update escalations set reason = '', resolution = ''
        where tenant_id = NEW.tenant_id and interaction_id = NEW.id;
    return NEW;
end;
$$;
