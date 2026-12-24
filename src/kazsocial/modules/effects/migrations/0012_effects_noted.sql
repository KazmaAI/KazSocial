-- 0012_effects_noted: the done sends of one kind that carry one fixed note.
--
-- A sender that could not finish its own record of a send marks the journal
-- row with a note, and finishes the record later from this. It does not read
-- the table. It asks on every turn and almost always finds nothing, so the
-- done rows that carry a note have an index of their own.

create index effect_journal_noted_idx on effect_journal (tenant_id, kind)
    where status = 'done' and detail <> '';

create function kazsocial_effects_noted(p_tenant uuid, p_kind text, p_note text)
    returns table (id uuid, idempotency_key text, external_id text, finished_at timestamptz)
    language sql
    stable
    as $$
    select e.id, e.idempotency_key, e.external_id, e.finished_at
    from effect_journal e
    where e.tenant_id = p_tenant and e.kind = p_kind and e.status = 'done'
        and e.detail <> '' and e.detail = p_note;
$$;
