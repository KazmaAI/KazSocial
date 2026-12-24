-- 0043_blank_ids: a publication id that is empty or only spaces is no id.
--
-- The protections for a post with no id (0040) look for no id, so a blank one
-- slipped past them. Every write passes this trigger. An id already stored is
-- never replaced by a blank one.

create function kazsocial_blank_publication_id()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP = 'UPDATE' and OLD.external_id !~ '^\s*$' then
        NEW.external_id := OLD.external_id;
    else
        NEW.external_id := null;
    end if;
    return NEW;
end;
$$;

create trigger conv_publications_blank_id
    before insert or update of external_id on conv_publications
    for each row when (NEW.external_id ~ '^\s*$')
    execute function kazsocial_blank_publication_id();

-- The stored ones. state is named so that the trigger of 0040 runs and applies
-- a request to stop that was kept for the post.
update conv_publications set external_id = null, state = state where external_id ~ '^\s*$';
