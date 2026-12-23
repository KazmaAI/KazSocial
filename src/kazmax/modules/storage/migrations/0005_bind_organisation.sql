-- 0005_bind_organisation: a function that is given an organisation binds it
-- when nothing is bound yet.
--
-- The database's owner calls such functions on a connection with no
-- organisation. A superuser skips row security, so it never showed; an owner
-- who is no superuser meets forced row security and is refused. A transaction
-- that is already bound keeps its organisation, so this opens no other one.
-- The setting ends with the transaction.

create function kazmax_bind_organisation(p_tenant uuid)
    returns void
    language plpgsql
    as $$
begin
    if nullif(current_setting('kazmax.tenant_id', true), '') is null then
        perform set_config('kazmax.tenant_id', p_tenant::text, true);
    end if;
end;
$$;
