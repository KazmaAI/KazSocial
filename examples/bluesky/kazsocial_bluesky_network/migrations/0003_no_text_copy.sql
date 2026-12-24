-- 0003: a sent reply's words are not copied here. Nothing reads the copy, and
-- it named the publication only: when the person's message was deleted or
-- erased, KazSocial cleared the draft and the copy kept the words. What stays
-- is which post was ours, and when the network said it was removed.

drop trigger bluesky_notes_no_tombstone_text on bluesky_notes;
drop function kazsocial_bluesky_refuse_tombstone_text();

create or replace function kazsocial_bluesky_on_network_deletion()
    returns trigger
    language plpgsql
    as $$
begin
    -- A lift changes nothing. A person and a post can share an external id:
    -- notes are about posts.
    if NEW.lifted_at is not null or NEW.subject is distinct from 'content' then
        return NEW;
    end if;
    update bluesky_notes
        set cleared_at = now()
        where tenant_id = NEW.tenant_id
          and account_id = NEW.account_id
          and external_id = NEW.external_id;
    return NEW;
end;
$$;

drop function kazsocial_bluesky_content_lock(uuid, uuid, text, text);
alter table bluesky_notes drop column body;
