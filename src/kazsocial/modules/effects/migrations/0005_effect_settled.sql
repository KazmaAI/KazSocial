-- 0005_effect_settled: whether a journal row still has a live send behind it.
--
-- Another module that holds an effect id (flows, for the answer slot) asks
-- this function instead of reading effect_journal. Absent is settled: there is
-- no send to wait for. Done, unknown and still running are not settled.

create function kazsocial_effect_settled(p_effect uuid)
    returns boolean
    language sql
    stable
    as $$
    select coalesce(
        (select status in ('refused', 'failed', 'reconciled_absent', 'abandoned')
         from effect_journal where id = p_effect),
        true);
$$;
