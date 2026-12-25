-- 0052_user_route: a platform that routes its webhooks by the account's own user
-- id keeps a tenant route "<network>:<external_id>". It goes when the account is
-- disconnected, in the same transaction, so another organisation can connect that
-- user. Another account of this organisation with the same platform id keeps it.
-- A network with no such route has nothing to drop.

create function kazsocial_drop_user_route()
    returns trigger
    language plpgsql
    set search_path = public, pg_temp
    as $$
begin
    if not exists (
        select 1 from conv_accounts
        where tenant_id = OLD.tenant_id and network = OLD.network
        and external_id = OLD.external_id and status <> 'disconnected'
    ) then
        perform kazsocial_drop_tenant_route(OLD.tenant_id, 'network_user_id', OLD.network || ':' || OLD.external_id);
    end if;
    return null;
end;
$$;

create trigger conv_accounts_user_route
    after update of status on conv_accounts
    for each row when (NEW.status = 'disconnected' and OLD.status <> 'disconnected')
    execute function kazsocial_drop_user_route();
