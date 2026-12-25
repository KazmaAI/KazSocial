-- 0015_delivered_or_not: whether a send may still be, or was, delivered.

-- The rows of kazsocial_effect_may_land (0013), asked for one effect. An effect
-- that is not stored was never sent.
create function kazsocial_effect_undelivered(p_tenant uuid, p_effect uuid)
    returns boolean
    language sql
    stable
    as $$
    select not exists (
        select 1 from effect_journal
        where tenant_id = p_tenant and id = p_effect
          and (status in ('pending', 'running', 'unknown', 'done', 'reconciled_done')
               or (status = 'reconciled_absent' and finished_at is null
                   and started_at is not null
                   and coalesce(reconciled_by, '') not like 'person:%')))
$$;
