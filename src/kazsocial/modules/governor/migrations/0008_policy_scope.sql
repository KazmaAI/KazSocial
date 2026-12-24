-- 0008_policy_scope: an approval policy applies only to its account and workspace.
--
-- The opener used to take the highest priority for the action. A policy for
-- another account, or another workspace, could approve a reply here.
-- A named policy is used only when it is active, for this action, and for
-- this account and workspace (a null account or workspace covers all of them).
-- Otherwise the request is refused. No other policy is substituted.
-- With no named policy, the most specific match wins: account and workspace,
-- then account, then workspace, then a policy for every account. Priority
-- breaks a tie inside that specificity. Two policies at that pair are a
-- conflict, and the request is refused. No match leaves the caller to open
-- a request with one approval and the default lifetime.

create function kazsocial_policy_specificity(p_account uuid, p_workspace uuid)
    returns integer
    language sql
    immutable
    as $$
    select case
        when p_account is not null and p_workspace is not null then 3
        when p_account is not null then 2
        when p_workspace is not null then 1
        else 0
    end;
$$;

create function kazsocial_resolve_approval_policy(
    p_tenant uuid,
    p_action text,
    p_account uuid,
    p_workspace uuid,
    p_named uuid
) returns table (policy_id uuid, required_approvals integer, expires_after_s integer)
    language plpgsql
    stable
    as $$
declare
    matches integer;
begin
    if p_named is not null then
        select p.id, p.required_approvals, p.expires_after_s
            into policy_id, required_approvals, expires_after_s
        from approval_policies p
        where p.tenant_id = p_tenant
          and p.id = p_named
          and p.active
          and p.action = p_action
          and (p.account_id is null or p.account_id = p_account)
          and (p.workspace_id is null or p.workspace_id = p_workspace);
        if not found then
            raise exception 'the required approval policy does not apply';
        end if;
        return next;
        return;
    end if;

    select chosen.id, chosen.required_approvals, chosen.expires_after_s, chosen.matches
        into policy_id, required_approvals, expires_after_s, matches
    from (
        select p.id, p.required_approvals, p.expires_after_s,
               count(*) over ()::integer as matches
        from approval_policies p
        where p.tenant_id = p_tenant
          and p.action = p_action
          and p.active
          and (p.account_id is null or p.account_id = p_account)
          and (p.workspace_id is null or p.workspace_id = p_workspace)
          and (kazsocial_policy_specificity(p.account_id, p.workspace_id), p.priority) = (
              select kazsocial_policy_specificity(q.account_id, q.workspace_id), q.priority
              from approval_policies q
              where q.tenant_id = p_tenant
                and q.action = p_action
                and q.active
                and (q.account_id is null or q.account_id = p_account)
                and (q.workspace_id is null or q.workspace_id = p_workspace)
              order by kazsocial_policy_specificity(q.account_id, q.workspace_id) desc,
                       q.priority desc
              limit 1
          )
    ) chosen
    limit 1;
    if not found then
        return;
    end if;
    if matches > 1 then
        raise exception 'approval policies conflict';
    end if;
    return next;
end;
$$;
