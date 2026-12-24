-- 0006_approval_binding: an approval is for one action and one text.
--
-- The request stores the action it was opened for. That action does not change.
-- The governor claims the request, before the send, only when the account,
-- the action, the interaction, the draft, the version and the content digest
-- are the same ones the approval recorded. governor_decisions stores the
-- same binding on the decision the permit names. A database that already
-- applied 0003 gains those columns here. A fresh database already has them.

alter table approval_requests add column if not exists action text not null default '';
alter table approval_requests add column if not exists account_id uuid;

alter table governor_decisions add column if not exists draft_id uuid;
alter table governor_decisions add column if not exists draft_version integer;
alter table governor_decisions add column if not exists content_digest text not null default '';

create or replace function kazsocial_guard_approval_action()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP = 'UPDATE' and NEW.action is distinct from OLD.action then
        raise exception 'the request action does not change';
    end if;
    if TG_OP = 'UPDATE' and NEW.account_id is distinct from OLD.account_id then
        raise exception 'the request account does not change';
    end if;
    return NEW;
end;
$$;

drop trigger if exists approval_requests_action on approval_requests;
create trigger approval_requests_action
    before update on approval_requests
    for each row execute function kazsocial_guard_approval_action();
