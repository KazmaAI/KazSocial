-- The record of an agent run for a draft whose message was edited keeps what
-- ran, not the old words.

create function kazsocial_clear_superseded_agent_text()
    returns trigger
    language plpgsql
    as $$
begin
    update agent_steps s set summary = null
        where s.tenant_id = NEW.tenant_id and s.run_id = any (array(
            select id from agent_runs where tenant_id = NEW.tenant_id and draft_id = NEW.id));
    update tool_calls t set arguments = '{}'::jsonb, result_summary = null
        where t.tenant_id = NEW.tenant_id and t.run_id = any (array(
            select id from agent_runs where tenant_id = NEW.tenant_id and draft_id = NEW.id));
    return NEW;
end;
$$;

create trigger conv_drafts_clear_superseded_agent
    after update of superseded_at on conv_drafts
    for each row when (OLD.superseded_at is null and NEW.superseded_at is not null)
    execute function kazsocial_clear_superseded_agent_text();
