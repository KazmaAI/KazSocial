-- Per workspace and day: how often a send was refused, and at which step. No words.
create function kazsocial_refusal_counts(p_tenant uuid, p_from timestamptz, p_to timestamptz, p_zone text)
    returns table (workspace_id uuid, day date, reason text, value bigint)
    language sql stable
    as $$
    select kazsocial_account_workspace(p_tenant, account_id), (decided_at at time zone p_zone)::date,
           coalesce(step, 'other'), count(*)
    from governor_decisions
    where tenant_id = p_tenant and outcome = 'deny' and decided_at >= p_from and decided_at < p_to
    group by 1, 2, 3
$$;
