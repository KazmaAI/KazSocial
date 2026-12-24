-- 0004_card_link: a card is decided on the link that issued it.
--
-- The channel recorded at issue does not change. A later press on another
-- connection cannot rewrite it, even when that connection belongs to the
-- same member and the original link is still valid.

create or replace function kazsocial_guard_approval_card()
    returns trigger
    language plpgsql
    as $$
declare
    link_ok boolean;
    digest text;
    is_draft boolean;
begin
    if TG_OP = 'DELETE' then
        if OLD.status <> 'pending' and pg_trigger_depth() = 1 then
            raise exception 'a decided card cannot be deleted';
        end if;
        return OLD;
    end if;
    if TG_OP = 'UPDATE' then
        if NEW.channel is distinct from OLD.channel then
            raise exception 'the card channel does not change';
        end if;
        if OLD.draft_id is distinct from NEW.draft_id
           or OLD.draft_version is distinct from NEW.draft_version
           or OLD.member_id is distinct from NEW.member_id
           or OLD.link_id is distinct from NEW.link_id
           or OLD.approval_request_id is distinct from NEW.approval_request_id
           or OLD.shown_digest is distinct from NEW.shown_digest then
            raise exception 'the card cannot change';
        end if;
        if OLD.status <> 'pending' then
            if NEW.status is distinct from OLD.status then
                raise exception 'the card is already decided';
            end if;
            if OLD.expires_at is distinct from NEW.expires_at
               or OLD.decided_at is distinct from NEW.decided_at
               or OLD.channel_message_id is distinct from NEW.channel_message_id then
                raise exception 'a decided card cannot change';
            end if;
            return NEW;
        end if;
    end if;
    if NEW.status is distinct from 'accepted' and NEW.status is distinct from 'rejected' then
        return NEW;
    end if;
    if now() >= NEW.expires_at then
        raise exception 'the card has expired';
    end if;
    NEW.decided_at := now();
    select verified_at is not null and revoked_at is null into link_ok
    from channel_links
    where tenant_id = NEW.tenant_id and id = NEW.link_id and member_id = NEW.member_id;
    if not coalesce(link_ok, false) then
        raise exception 'the card is not from a linked member';
    end if;
    is_draft := kazsocial_request_has_draft(NEW.tenant_id, NEW.approval_request_id);
    if is_draft then
        if kazsocial_draft_version(NEW.tenant_id, NEW.draft_id) is distinct from NEW.draft_version then
            raise exception 'the card is void';
        end if;
    else
        digest := kazsocial_request_digest(NEW.tenant_id, NEW.approval_request_id);
        if digest is null or digest = '' or digest is distinct from NEW.shown_digest then
            raise exception 'the card is void';
        end if;
    end if;
    insert into approval_decisions (
        id, tenant_id, request_id, decided_by, decision,
        channel, channel_message_id, draft_version, subject_digest)
    values (
        gen_random_uuid(), NEW.tenant_id, NEW.approval_request_id, NEW.member_id,
        case when NEW.status = 'accepted' then 'approve' else 'reject' end,
        NEW.channel, NEW.channel_message_id, NEW.draft_version, NEW.shown_digest);
    return NEW;
end;
$$;
