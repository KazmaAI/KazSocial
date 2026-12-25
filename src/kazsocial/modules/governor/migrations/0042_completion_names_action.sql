-- A decided request says what it was for and who asked: a deletion has no
-- waiting run to read them from. Otherwise as 0010.
create or replace function kazsocial_record_approval_completion()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP <> 'UPDATE' or NEW.status is not distinct from OLD.status then
        return NEW;
    end if;
    if NEW.status not in (
        'approved', 'rejected', 'changes_requested', 'expired',
        'superseded', 'cancelled', 'escalated'
    ) then
        return NEW;
    end if;
    insert into domain_events (
        id, tenant_id, event_type, workspace_id, aggregate_type, aggregate_id,
        actor_kind, payload)
    select gen_random_uuid(), NEW.tenant_id,
        case when NEW.status = 'expired' then 'approvals.expired'
             else 'approvals.decided' end,
        NEW.workspace_id, 'approval_request', NEW.id::text, 'system',
        jsonb_build_object(
            'status', NEW.status,
            'subject_id', NEW.subject_id,
            'draft_id', NEW.draft_id,
            'draft_version', NEW.draft_version,
            'action', NEW.action,
            'requested_by', NEW.requested_by)
    on conflict do nothing;
    return NEW;
end;
$$;
