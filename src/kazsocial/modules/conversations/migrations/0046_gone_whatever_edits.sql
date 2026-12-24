-- 0046_gone_whatever_edits: a message the platform says is gone is cleared.
--
-- The send that hears it clears the message at once, whatever was edited. What
-- is left over after a stop or a failed clearing follows the same rule: an
-- edit, of the same words or of others, brings no message back, so it does not
-- keep its words.

create or replace function kazsocial_gone_not_cleared(p_tenant uuid, p_detail text)
    returns table (account_id uuid, external_id text)
    language sql
    stable
    as $$
    select i.account_id, i.external_id
    from conv_publications p
    join conv_drafts d on d.tenant_id = p.tenant_id and d.id = p.draft_id
    join conv_interactions i on i.tenant_id = d.tenant_id and i.id = d.in_reply_to_id
    where p.tenant_id = p_tenant
      and ((p.state = 'failed' and p.detail = p_detail)
           or kazsocial_effect_refused_as(p.tenant_id, p.effect_id, p_detail))
      and i.deleted_on_network_at is null and i.external_id <> ''
    order by random()
    limit 20
$$;
