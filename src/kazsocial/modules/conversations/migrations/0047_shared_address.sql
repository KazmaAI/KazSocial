-- 0047_shared_address: an address that has served more than one account.
--
-- A report that names no account may be a late one for an account that has left
-- its address. So an address that ever served two platform accounts stays marked
-- on those still on it, and such a report is stored by none of them. An account
-- that takes another address leaves the mark behind.

alter table conv_accounts add column webhook_shared boolean not null default false;

create function kazsocial_leaves_address()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.webhook_path_hash is distinct from OLD.webhook_path_hash then
        NEW.webhook_shared := false;
    end if;
    return NEW;
end;
$$;

create trigger conv_accounts_leaves_address
    before update of webhook_path_hash on conv_accounts
    for each row execute function kazsocial_leaves_address();

-- Marks every account of an address once a second platform account is on it,
-- and one that joins an address already marked.
create function kazsocial_note_shared_address()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.webhook_path_hash is not null then
        update conv_accounts a set webhook_shared = true
            where a.tenant_id = NEW.tenant_id and a.webhook_path_hash = NEW.webhook_path_hash
              and not a.webhook_shared
              and exists (
                  select 1 from conv_accounts o
                  where o.tenant_id = a.tenant_id and o.webhook_path_hash = a.webhook_path_hash
                    and (o.webhook_shared or o.external_id <> a.external_id));
    end if;
    return null;
end;
$$;

create trigger conv_accounts_shared_address
    after insert or update of webhook_path_hash on conv_accounts
    for each row execute function kazsocial_note_shared_address();
