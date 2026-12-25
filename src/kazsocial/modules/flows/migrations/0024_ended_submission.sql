-- A member's submission that ends refused or failed gives the draft back and
-- retires its approval, so submitting again asks again.
create function kazsocial_flows_submission_ended()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_retire_approval(NEW.approval_request_id);
    perform kazsocial_reopen_draft(NEW.tenant_id, NEW.draft_id);
    return NEW;
end;
$$;

create trigger flow_runs_submission_ended
    after update of status on flow_runs
    for each row
    when (OLD.status = 'waiting_for_approval' and NEW.status in ('refused', 'failed')
          and NEW.asked_by is not null and NEW.draft_id is not null)
    execute function kazsocial_flows_submission_ended();
