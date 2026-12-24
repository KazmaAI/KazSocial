-- 0008_unread_refusal: a send that stopped because a read failed never happened.
--
-- Such a row is refused, has no finish time (nothing reached the network) and
-- its detail starts with 'could-not-tell:'. It is not an answer about the send:
-- the approval recovery and the permit for a claimed approval read it as no
-- journal row, and the next delivery claims the same row again.

create or replace function kazsocial_effect_status(p_tenant uuid, p_key text)
    returns text
    language sql
    stable
    as $$
    select status from effect_journal
    where tenant_id = p_tenant and idempotency_key = p_key
      and not (status = 'refused' and finished_at is null
               and coalesce(detail, '') like 'could-not-tell:%');
$$;

-- The unread row under this key, locked, or null.
create function kazsocial_unread_effect(p_tenant uuid, p_key text)
    returns uuid
    language sql
    as $$
    select id from effect_journal
        where tenant_id = p_tenant and idempotency_key = p_key
          and status = 'refused' and finished_at is null
          and coalesce(detail, '') like 'could-not-tell:%'
        for update;
$$;

-- Run that row again: the same key, the next attempt.
create function kazsocial_rerun_unread_effect(
    p_tenant uuid, p_effect uuid, p_digest text, p_actor_kind text, p_actor_id uuid)
    returns void
    language sql
    as $$
    update effect_journal
        set status = 'running', attempt = attempt + 1, detail = '',
            request_digest = p_digest, actor_kind = p_actor_kind,
            actor_id = p_actor_id, started_at = now()
        where tenant_id = p_tenant and id = p_effect
          and status = 'refused' and finished_at is null
          and coalesce(detail, '') like 'could-not-tell:%';
$$;
