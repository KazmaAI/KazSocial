-- 0046_first_connection: what was written before this organisation connected
-- the account gets no automatic work.
--
-- A platform delivers a message again after the account moved to another
-- organisation, and the one that had it may have answered. Such a message is
-- stored for people to see. Its own time, the platform's, is compared with the
-- account's first connection here: connected_at moves on each new sign-in.

alter table conv_accounts add column first_connected_at timestamptz;

create function kazsocial_first_connection()
    returns trigger
    language plpgsql
    as $$
begin
    NEW.first_connected_at := NEW.connected_at;
    return NEW;
end;
$$;

create trigger conv_accounts_first_connection
    before insert on conv_accounts
    for each row execute function kazsocial_first_connection();

-- Wherever work is made or queued again: intake, an edit, a release.
create function kazsocial_no_work_before_connection()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.status = 'pending' and exists (
        select 1 from conv_interactions i
        join conv_accounts a on a.tenant_id = i.tenant_id and a.id = i.account_id
        where i.tenant_id = NEW.tenant_id and i.id = NEW.interaction_id
          and i.occurred_at < coalesce(a.first_connected_at, a.connected_at)
    ) then
        NEW.status := 'cancelled';
        NEW.last_error := 'written before this organisation connected the account';
    end if;
    return NEW;
end;
$$;

create trigger conv_intake_work_first_connection
    before insert or update of status on conv_intake_work
    for each row execute function kazsocial_no_work_before_connection();
