-- 0039_version_text: the words of one draft version, for the module that showed them.
--
-- Null when the version is gone or its words were erased.

create function kazsocial_draft_version_text(p_tenant uuid, p_draft uuid, p_number integer)
    returns text
    language sql
    stable
    as $$
    select nullif(text, '') from conv_draft_versions
    where tenant_id = p_tenant and draft_id = p_draft and number = p_number;
$$;
