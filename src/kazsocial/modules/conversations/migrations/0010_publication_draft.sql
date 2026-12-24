-- 0010_publication_draft: the draft whose publication one journalled send carried.
--
-- The journal names no draft. The publication does, and it is written before
-- the network is called, so a send that happened always has one.

create function kazsocial_publication_draft(p_tenant uuid, p_effect uuid)
    returns uuid
    language sql
    stable
    as $$
    select draft_id from conv_publications
    where tenant_id = p_tenant and effect_id = p_effect
    order by created_at desc
    limit 1;
$$;
