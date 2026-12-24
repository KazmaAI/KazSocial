-- The record of an agent run for a draft whose source is gone keeps what ran,
-- not the words: step summaries and tool arguments and results are blanked.

create function kazsocial_erase_agent_text()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.source_erased_at is null or (
            NEW.source_erased_cause <> 'deleted' and kazsocial_legal_hold_keeps(
                NEW.tenant_id, 'agent_traces',
                kazsocial_draft_subject_digest(NEW.tenant_id, NEW.id))) then
        return NEW;
    end if;
    update agent_steps s set summary = null
        where s.tenant_id = NEW.tenant_id and s.run_id = any (array(
            select id from agent_runs where tenant_id = NEW.tenant_id and draft_id = NEW.id));
    update tool_calls t set arguments = '{}'::jsonb, result_summary = null
        where t.tenant_id = NEW.tenant_id and t.run_id = any (array(
            select id from agent_runs where tenant_id = NEW.tenant_id and draft_id = NEW.id));
    return NEW;
end;
$$;

create trigger conv_drafts_erase_agent
    after update of source_erased_at on conv_drafts
    for each row execute function kazsocial_erase_agent_text();
