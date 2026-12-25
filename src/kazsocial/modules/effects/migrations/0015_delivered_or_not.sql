-- 0015_delivered_or_not: whether a send may still be, or was, delivered; and
-- what the platform said of a send whose own record could not be stored.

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

-- 'withdrawn': the platform said consent was withdrawn. 'gone': it said the
-- message answered is gone. Written with the unknown outcome, and emptied once
-- it has been applied.
alter table effect_journal add column platform_said text not null default ''
    check (platform_said in ('', 'withdrawn', 'gone'));
create index effect_journal_said_idx on effect_journal (tenant_id, created_at)
    where platform_said <> '';

-- What is still to be applied. Ids only: the account is the target, the
-- message is named by the send's key.
create function kazsocial_effects_said(p_tenant uuid)
    returns table (effect_id uuid, said text, account_id text, interaction_id text)
    language sql
    stable
    as $$
    select id, platform_said, target, split_part(idempotency_key, ':', 2)
    from effect_journal
    where tenant_id = p_tenant and platform_said <> ''
    order by created_at, id
    limit 100
$$;

create function kazsocial_effect_said_applied(p_tenant uuid, p_effect uuid)
    returns void
    language sql
    as $$
    update effect_journal set platform_said = ''
        where tenant_id = p_tenant and id = p_effect
$$;
