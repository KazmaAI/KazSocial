-- Per workspace, day and currency: the known cost of model calls, and the calls with no known price.
create function kazsocial_model_costs(p_tenant uuid, p_from timestamptz, p_to timestamptz, p_zone text)
    returns table (workspace_id uuid, day date, currency text, cost_micros bigint, unknown_calls bigint)
    language sql stable
    as $$
    select u.workspace_id, (u.occurred_at at time zone p_zone)::date, u.currency::text,
           coalesce(sum(u.cost_micros), 0)::bigint, count(*) filter (where u.cost_micros is null)
    from model_usage u
    where u.tenant_id = p_tenant and u.occurred_at >= p_from and u.occurred_at < p_to
    group by 1, 2, 3
$$;
