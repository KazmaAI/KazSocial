-- 0045_withdrawn_connection: a withdrawn consent is a fact about one sign-in.
--
-- withdrawn_connected_at is the connected_at of the sign-in whose consent was
-- withdrawn. While the account carries no later one it stays disconnected,
-- whatever writes its status: a stale save cannot open it again.
alter table conv_accounts add column withdrawn_connected_at timestamptz;

create function kazsocial_keep_withdrawn()
    returns trigger
    language plpgsql
    as $$
begin
    -- The mark is never taken back and never moves to an earlier sign-in.
    if NEW.withdrawn_connected_at is null
       or NEW.withdrawn_connected_at < OLD.withdrawn_connected_at then
        NEW.withdrawn_connected_at := OLD.withdrawn_connected_at;
    end if;
    if NEW.connected_at <= NEW.withdrawn_connected_at then
        NEW.status := 'disconnected';
    end if;
    return NEW;
end;
$$;

create trigger conv_accounts_keep_withdrawn
    before update on conv_accounts
    for each row when (
        OLD.withdrawn_connected_at is not null or NEW.withdrawn_connected_at is not null)
    execute function kazsocial_keep_withdrawn();

-- An erasing recorded and not finished belongs to the sign-in it has now.
update conv_accounts set withdrawn_connected_at = connected_at
    where status = 'disconnected' and erase_due_at is not null;
