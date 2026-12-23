-- 0029_send_bindings: what a send is bound to, answered by this module.
--
-- The workspace of a connected account is the stored one. A caller's context
-- may name another, or none, and a stop switch of the workspace must still be
-- found.

create function kazmax_account_workspace(p_tenant uuid, p_account uuid)
    returns uuid
    language sql
    stable
    as $$
    select workspace_id from conv_accounts
    where tenant_id = p_tenant and id = p_account;
$$;
