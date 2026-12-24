-- 0013_may_still_land: whether another attempt to answer an interaction may
-- still land, or has.
--
-- A send's key is action:interaction[:draft]:version[:e<revision>], and its
-- target is the account. All of them are asked, whatever key each has. A row
-- that is pending, running or unknown may land. So may an absent answer with no
-- finish time: that attempt was not heard from, and its finish then records it
-- as done. A row that never started cannot, and a person's finding settles one.
-- A done row has landed. The key of the send that asks is not counted: its own
-- row is read by its key.

create function kazsocial_effect_may_land(
    p_tenant uuid, p_account uuid, p_interaction text, p_key text)
    returns uuid
    language sql
    stable
    as $$
    select id from effect_journal
    where tenant_id = p_tenant and target = p_account::text
      and split_part(idempotency_key, ':', 2) = p_interaction
      and idempotency_key <> p_key
      and (status in ('pending', 'running', 'unknown', 'done', 'reconciled_done')
           or (status = 'reconciled_absent' and finished_at is null
               and started_at is not null
               and coalesce(reconciled_by, '') not like 'person:%'))
    order by created_at desc, id
    limit 1;
$$;

create index effect_journal_answer_idx
    on effect_journal (tenant_id, target, (split_part(idempotency_key, ':', 2)));
