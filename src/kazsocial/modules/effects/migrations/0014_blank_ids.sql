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

-- A higher module asks whether a send ended refused with one stored detail, and
-- does not read the table.
create function kazsocial_effect_refused_as(p_tenant uuid, p_effect uuid, p_detail text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from effect_journal
        where tenant_id = p_tenant and id = p_effect
          and status = 'refused' and detail = p_detail)
$$;
