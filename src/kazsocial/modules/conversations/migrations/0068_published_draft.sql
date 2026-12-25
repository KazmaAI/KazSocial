-- A draft whose words were published is published: it takes no new version and
-- no longer counts as waiting.
create function kazsocial_draft_published()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_drafts set state = 'published'
        where tenant_id = NEW.tenant_id and id = NEW.draft_id
          and state in ('drafting', 'submitted', 'approved', 'scheduled');
    return NEW;
end;
$$;

create trigger conv_publications_draft
    after insert or update of state on conv_publications
    for each row when (NEW.state = 'published' and NEW.draft_id is not null)
    execute function kazsocial_draft_published();
