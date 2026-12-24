-- Work for content deleted on its network is cancelled, not run.
-- A deletion arrives after intake stored the interaction and its pending work.
-- The worker must not draft against it, so the work ends here with a reason.

alter table conv_intake_work drop constraint conv_intake_work_status_check;
alter table conv_intake_work add constraint conv_intake_work_status_check
    check (status in ('pending', 'claimed', 'done', 'failed', 'cancelled'));

create index conv_interactions_deleted_idx
    on conv_interactions (tenant_id, id) where deleted_on_network_at is not null;

create function kazsocial_cancel_deleted_intake_work()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_intake_work w
        set status = 'cancelled',
            claimed_at = null,
            claim_token = null,
            claim_expires_at = null,
            next_attempt_at = null,
            last_error = 'the content was deleted on its network'
        from conv_interactions i
        where i.tenant_id = NEW.tenant_id
          and i.deleted_on_network_at is not null
          and w.tenant_id = i.tenant_id
          and w.interaction_id = i.id
          and w.status in ('pending', 'claimed');
    return NEW;
end;
$$;

create trigger conv_network_deletions_cancel_work
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_cancel_deleted_intake_work();
