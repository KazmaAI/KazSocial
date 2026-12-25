-- The text of the version a send named, not a later edit of the draft.
-- The effect's key carries that version. The publication does not.

drop function kazsocial_draft_of_effect(uuid, uuid, uuid);

create function kazsocial_draft_of_effect(
    p_tenant uuid, p_effect uuid, p_account uuid, p_version integer)
    returns table (text text, reply_to text)
    language sql
    stable
    as $$
    select v.text, i.external_id
    from conv_publications as p
    join conv_drafts as d on d.tenant_id = p.tenant_id and d.id = p.draft_id
    join conv_draft_versions as v
        on v.tenant_id = d.tenant_id and v.draft_id = d.id and v.number = p_version
    left join conv_interactions as i
        on i.tenant_id = d.tenant_id and i.id = d.in_reply_to_id
    where p.tenant_id = p_tenant and p.effect_id = p_effect and p.account_id = p_account
    limit 1
$$;
