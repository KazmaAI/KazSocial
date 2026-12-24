-- 0009_resolve_by_person: the doorway for a person's finding about an unknown send.
--
-- Settling a send changes rows of modules above this one, and only the module
-- that asks about sends knows when its asking has ended. That module replaces
-- kazsocial_resolve_by_person. Until it does, nothing is recorded.

-- One effect, locked, so two findings cannot both be written.
create function kazsocial_lock_effect(p_tenant uuid, p_effect uuid)
    returns setof effect_journal
    language sql
    as $$
    select * from effect_journal
        where tenant_id = p_tenant and id = p_effect
        for update;
$$;

create function kazsocial_resolve_by_person(
    p_tenant uuid, p_effect uuid, p_member uuid, p_happened boolean, p_note text, p_trace text)
    returns setof effect_journal
    language plpgsql
    as $$
begin
    raise exception 'No installed module can settle this action. لا توجد وحدة تحسم هذا الإجراء.'
        using errcode = 'check_violation';
end;
$$;
