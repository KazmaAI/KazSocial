-- A submitted draft whose send ended without going is its writer's again: it
-- can be changed and submitted once more. One that left, or may have, stays.
create function kazsocial_reopen_draft(p_tenant uuid, p_draft uuid) returns void
    language sql
    as $$
    update conv_drafts d set state = 'drafting'
        where d.tenant_id = p_tenant and d.id = p_draft and d.state = 'submitted'
          and not exists (
              select 1 from conv_publications p
              where p.tenant_id = p_tenant and p.draft_id = p_draft
                and p.state in ('pending', 'published', 'outcome_unknown'))
$$;
