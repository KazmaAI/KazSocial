-- 0020_member_locale: a member's language, for a module that may not read the table.
--
-- The preference is the language staff chose. With no row, English.

create function kazsocial_member_locale(p_tenant uuid, p_member uuid)
    returns text
    language sql
    stable
    as $$
    select coalesce(
        (select locale from member_preferences
         where tenant_id = p_tenant and member_id = p_member),
        'en');
$$;

create function kazsocial_member_known(p_tenant uuid, p_member uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from members where tenant_id = p_tenant and id = p_member);
$$;
