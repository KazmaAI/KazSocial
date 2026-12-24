-- 0026_draft_requests: the requests of a draft, for a module that keeps a copy
-- of its words.

create function kazsocial_request_draft(p_tenant uuid, p_request uuid)
    returns uuid
    language sql
    stable
    as $$
    select draft_id from approval_requests where tenant_id = p_tenant and id = p_request
$$;

create function kazsocial_requests_of_draft(p_tenant uuid, p_draft uuid)
    returns setof uuid
    language sql
    stable
    as $$
    select id from approval_requests where tenant_id = p_tenant and draft_id = p_draft
$$;

-- A comment on a superseded draft quotes words that are gone.
create function kazsocial_clear_superseded_comments()
    returns trigger
    language plpgsql
    as $$
begin
    update draft_comments set body = ''
        where tenant_id = NEW.tenant_id and body <> '' and request_id in (
            select id from approval_requests
            where tenant_id = NEW.tenant_id and draft_id = NEW.id);
    return NEW;
end;
$$;

create trigger conv_drafts_clear_superseded_comments
    after update of superseded_at on conv_drafts
    for each row when (OLD.superseded_at is null and NEW.superseded_at is not null)
    execute function kazsocial_clear_superseded_comments();
