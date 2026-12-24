-- 0043_gone_not_cleared: "the platform says it is gone" outlives a crash.
--
-- A send refused because the message no longer exists records that on its
-- publication and on its journal row, before the words are cleared. Whoever
-- comes next asks here which messages still have their words and clears them.
-- A message edited after that send is another text and is left.

create index conv_publications_failed_idx on conv_publications (tenant_id)
    where state = 'failed';

create function kazsocial_gone_not_cleared(p_tenant uuid, p_detail text)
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
           or exists (select 1 from effect_journal e
                      where e.tenant_id = p.tenant_id and e.id = p.effect_id
                        and e.status = 'refused' and e.detail = p_detail))
      and i.deleted_on_network_at is null and i.external_id <> ''
      and (i.edited_at is null or i.edited_at <= p.created_at)
    order by random()
    limit 20
$$;
