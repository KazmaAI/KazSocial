-- 0014_blank_ids: an effect's external id that is empty or only spaces is no id.

create function kazsocial_blank_effect_id()
    returns trigger
    language plpgsql
    as $$
begin
    NEW.external_id := null;
    return NEW;
end;
$$;

create trigger effect_journal_blank_id
    before insert or update of external_id on effect_journal
    for each row when (NEW.external_id ~ '^\s*$')
    execute function kazsocial_blank_effect_id();

update effect_journal set external_id = null where external_id ~ '^\s*$';
