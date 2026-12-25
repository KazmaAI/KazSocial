-- 0038_decided_at: when a request was decided, for a module that may not read the table.
create function kazsocial_approval_decided_at(p_request uuid) returns timestamptz
    language sql
    stable
    as $$
    select decided_at from approval_requests where id = p_request
$$;
