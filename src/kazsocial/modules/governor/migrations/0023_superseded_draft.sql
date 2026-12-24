-- 0023_superseded_draft: an approval of an answer to words that have changed.
--
-- A request for a superseded draft that was not yet claimed is superseded too,
-- as one is when the draft gets a new version.

create function kazsocial_supersede_on_edit()
    returns trigger
    language plpgsql
    as $$
begin
    update approval_requests
        set status = 'superseded'
        where tenant_id = NEW.tenant_id
          and draft_id = NEW.id
          and status in ('pending', 'approved')
          and claimed_at is null
          and executed_at is null;
    return NEW;
end;
$$;

create trigger conv_drafts_supersede_on_edit
    after update of superseded_at on conv_drafts
    for each row when (OLD.superseded_at is null and NEW.superseded_at is not null)
    execute function kazsocial_supersede_on_edit();
