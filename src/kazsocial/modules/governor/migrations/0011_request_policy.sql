-- 0011_request_policy: the policy a stored approval request was opened under.
--
-- The flow's waiting run stores the request it waits for. Reading that
-- request's policy from the flow is a read of this module's table, so it is
-- this module's function, not the flow's SQL.

create function kazsocial_request_policy(p_request uuid)
    returns uuid
    language sql
    stable
    as $$
    select policy_id from approval_requests where id = p_request;
$$;

create function kazsocial_request_state(p_request uuid)
    returns text
    language sql
    stable
    as $$
    select status from approval_requests where id = p_request;
$$;

-- The newest request for one exact binding, whatever its status. A waiting run
-- that lost its request id adopts this one, or opens a replacement only when the
-- newest is superseded. A rejected or expired request is left to its completion.
create function kazsocial_latest_request(
    p_subject uuid, p_draft uuid, p_version integer, p_action text, p_account uuid
)
    returns table (id uuid, status text, policy_id uuid)
    language sql
    stable
    as $$
    select request.id, request.status, request.policy_id
    from approval_requests as request
    where request.subject_id = p_subject
      and request.draft_id = p_draft
      and request.draft_version = p_version
      and request.action = p_action
      and request.account_id = p_account
    order by request.created_at desc, request.id desc
    limit 1;
$$;
