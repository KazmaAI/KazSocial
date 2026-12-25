-- People are searched by their folded name and handle. Python folds (kernel.text.fold is the
-- one normaliser); null means not folded yet, and any change of a name makes it null again.
create extension if not exists pg_trgm;

alter table conv_people add column search_folded text;

create function kazsocial_unfold_person()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.handle is distinct from OLD.handle
       or NEW.display_name is distinct from OLD.display_name then
        NEW.search_folded := null;
    end if;
    return NEW;
end;
$$;

-- The name sorts it after the other triggers on this table, which may blank a name.
create trigger conv_people_zz_unfold before update on conv_people
    for each row execute function kazsocial_unfold_person();

create index conv_people_search_idx on conv_people using gin (search_folded gin_trgm_ops);
create index conv_people_unfolded_idx on conv_people (tenant_id, account_id)
    where search_folded is null;
