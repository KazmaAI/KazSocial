-- What the health checks, the alerts and the home screen ask of conversations. No names, no words.
create function kazsocial_accounts_needing_sign_in(p_tenant uuid) returns setof uuid
    language sql stable
    as $$
    select id from conv_accounts where tenant_id = p_tenant and status = 'needs_reauth'
$$;

-- Messages still waiting that were received before a time.
create function kazsocial_waiting_messages(p_tenant uuid, p_before timestamptz) returns bigint
    language sql stable
    as $$
    select count(*) from conv_intake_work w
    join conv_interactions i on i.tenant_id = w.tenant_id and i.id = w.interaction_id
    where w.tenant_id = p_tenant and w.status <> 'done' and i.received_at < p_before
$$;

-- Per workspace and day of receipt: received, answered, waiting, and the seconds the answers took.
create function kazsocial_message_counts(p_tenant uuid, p_from timestamptz, p_to timestamptz, p_zone text)
    returns table (workspace_id uuid, day date, metric text, value bigint)
    language sql stable
    as $$
    with received as (
        select a.workspace_id as workspace, (i.received_at at time zone p_zone)::date as day,
               (select min(p.published_at) from conv_drafts d
                join conv_publications p on p.tenant_id = d.tenant_id and p.draft_id = d.id
                where d.tenant_id = p_tenant and d.in_reply_to_id = i.id
                  and p.published_at is not null) as answered_at,
               i.received_at,
               exists (select 1 from conv_intake_work w
                       where w.tenant_id = p_tenant and w.interaction_id = i.id
                         and w.status <> 'done') as waiting
        from conv_interactions i
        join conv_accounts a on a.tenant_id = i.tenant_id and a.id = i.account_id
        where i.tenant_id = p_tenant and i.received_at >= p_from and i.received_at < p_to
    )
    select workspace, day, m.metric, m.value
    from (select workspace, day, count(*) as received,
                 count(answered_at) as answered,
                 count(*) filter (where waiting and answered_at is null) as waiting,
                 coalesce(sum(greatest(extract(epoch from answered_at - received_at), 0)), 0)::bigint
                     as answer_seconds
          from received group by workspace, day) t
    cross join lateral (values ('received', t.received), ('answered', t.answered),
                               ('waiting', t.waiting), ('answer_seconds', t.answer_seconds)) as m(metric, value)
$$;
