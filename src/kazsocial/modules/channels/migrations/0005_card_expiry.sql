-- 0005_card_expiry: an expired card closes the request when no live card remains.
--
-- A press that finds the card past its time marks that one card expired.
-- The request used to stay pending, and the waiting reply stayed with it.
-- Another card that can still be decided keeps the request open.

create function kazsocial_expire_request_without_a_live_card(p_tenant uuid, p_request uuid)
    returns void
    language plpgsql
    as $$
begin
    if exists (
        select 1 from channel_approval_cards as card
        where card.tenant_id = p_tenant
          and card.approval_request_id = p_request
          and card.status = 'pending'
          and card.expires_at > now()
    ) then
        return;
    end if;
    update approval_requests
        set status = 'expired'
        where tenant_id = p_tenant
          and id = p_request
          and status = 'pending'
          and executed_at is null;
end;
$$;

create function kazsocial_expire_card_request()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP = 'UPDATE'
       and NEW.status = 'expired'
       and OLD.status is distinct from 'expired' then
        perform kazsocial_expire_request_without_a_live_card(
            NEW.tenant_id, NEW.approval_request_id);
    end if;
    return NEW;
end;
$$;

drop trigger if exists channel_approval_cards_expiry on channel_approval_cards;
create trigger channel_approval_cards_expiry
    after update on channel_approval_cards
    for each row execute function kazsocial_expire_card_request();
