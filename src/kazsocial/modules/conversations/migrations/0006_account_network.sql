-- 0006_account_network: the network stored for one connected account.
--
-- A higher module asks with this function. It does not read the table.

create function kazsocial_account_network(p_tenant uuid, p_account uuid)
    returns text
    language sql
    as $$
    select network from conv_accounts
        where tenant_id = p_tenant and id = p_account
        for share;
$$;
