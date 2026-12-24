-- 0030_stale_writes: what a save made from an earlier read cannot undo.
--
-- A person's opt-out and a restriction are lifted by no update. A later
-- consent transition would be a migration of its own. A publication of a
-- draft whose source was erased holds no words.

create function kazsocial_keep_person_stops()
    returns trigger
    language plpgsql
    as $$
begin
    if 'never_reply' = any (OLD.tags) and not ('never_reply' = any (NEW.tags)) then
        NEW.tags := array_append(NEW.tags, 'never_reply');
    end if;
    if OLD.restricted then
        NEW.restricted := true;
    end if;
    return NEW;
end;
$$;

create trigger conv_people_keep_stops
    before update on conv_people
    for each row execute function kazsocial_keep_person_stops();

create function kazsocial_publication_erased_detail()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.detail <> '' and exists (
        select 1 from conv_drafts
            where tenant_id = NEW.tenant_id and id = NEW.draft_id
              and source_erased_at is not null
    ) then
        NEW.detail := '';
    end if;
    return NEW;
end;
$$;

create trigger conv_publications_erased_detail
    before insert or update on conv_publications
    for each row execute function kazsocial_publication_erased_detail();
