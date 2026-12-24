-- 0011_never_left: whether a journal key proves that its send did not leave.
--
-- Another draft of the same reply may take a key of its own only on that proof.
-- A refusal, an unread row and a finished absent answer are proof. An absent
-- answer with no finish time is not: the attempt may still be on its way, and
-- its finish then records the send as done (journal ``finish``).

create function kazsocial_effect_never_left(p_tenant uuid, p_key text)
    returns boolean
    language sql
    stable
    as $$
    select coalesce((
        select status in ('refused', 'failed', 'abandoned')
            or (status = 'reconciled_absent' and finished_at is not null)
        from effect_journal
        where tenant_id = p_tenant and idempotency_key = p_key
    ), false);
$$;
