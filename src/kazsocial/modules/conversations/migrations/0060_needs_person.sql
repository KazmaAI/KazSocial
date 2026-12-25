-- 0060_needs_person: the agent's mark that a person must look at a version.
--
-- It is written with the version, in the same insert, and it is never taken
-- off: a person's approval of that version, or a later version a person wrote,
-- is what ends it. The reason is fixed words. Where a version's words are
-- blanked, the reason goes with them.

alter table conv_draft_versions
    add column needs_person boolean not null default false,
    add column person_reason text not null default '';

create function kazsocial_keep_person_mark() returns trigger
    language plpgsql
    as $$
begin
    if TG_OP = 'UPDATE' then
        NEW.needs_person := NEW.needs_person or OLD.needs_person;
    end if;
    if NEW.text = '' then
        NEW.person_reason := '';
    end if;
    return NEW;
end;
$$;

-- Named to run after conv_draft_versions_zz_superseded, which may blank the words.
create trigger conv_draft_versions_zzz_person_mark
    before insert or update on conv_draft_versions
    for each row execute function kazsocial_keep_person_mark();

-- A version that is not there counts as marked.
create function kazsocial_version_needs_person(p_tenant uuid, p_draft uuid, p_version integer)
    returns boolean
    language sql
    stable
    as $$
    select coalesce((
        select needs_person from conv_draft_versions
        where tenant_id = p_tenant and draft_id = p_draft and number = p_version
    ), true);
$$;
