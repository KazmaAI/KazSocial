-- 0007_unresolved: the effects nobody has an answer for, and one effect's state.
--
-- A pending or running row may be asked about only after its delivery lease,
-- the same 60 seconds kazsocial_reconcile_effect uses. An unknown row may be
-- asked about at once. A higher module asks here and does not read the table.

create index effect_journal_unresolved_idx on effect_journal (tenant_id)
    where status in ('pending', 'running', 'unknown');

create function kazsocial_unresolved_effects(p_tenant uuid)
    returns table (id uuid, ask_from timestamptz)
    language sql
    stable
    as $$
    select e.id,
        case when e.status = 'unknown' then e.created_at
             else e.created_at + interval '60 seconds' end
    from effect_journal e
    where e.tenant_id = p_tenant and e.status in ('pending', 'running', 'unknown');
$$;

create function kazsocial_effect_state(p_effect uuid)
    returns text
    language sql
    stable
    as $$
    select status from effect_journal where id = p_effect;
$$;
