-- 0058_draft_wrote: whether a member wrote words into a draft. Asked by the
-- governor, which counts such a member as an author.

create function kazsocial_draft_wrote(p_tenant uuid, p_draft uuid, p_member uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_draft_versions
        where tenant_id = p_tenant and draft_id = p_draft
          and written_by = p_member and not by_agent
    )
$$;
