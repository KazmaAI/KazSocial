-- A new post answers no message, so the final question is asked with no
-- interaction. That is not a deleted message. Everything else it asks of the
-- account, the people and the draft holds as before.
create or replace function kazsocial_dispatch_revoked(
    p_tenant uuid, p_interaction uuid, p_draft uuid, p_people uuid[]
) returns text
language sql
stable
as $$
    select case
        when not kazsocial_tenant_active(p_tenant) then 'suspended'
        when p_interaction is not null
             and (i.id is null or i.deleted_on_network_at is not null) then 'deleted'
        when exists (
            select 1 from conv_accounts a
                where a.tenant_id = p_tenant and a.id = i.account_id
                  and a.withdrawn_at is not null
        ) or kazsocial_platform_noted(p_tenant, i.account_id, null) then 'closed'
        when kazsocial_platform_noted(p_tenant, i.account_id, i.id) then 'deleted'
        when exists (
            select 1 from conv_people p
                where p.tenant_id = p_tenant and p.id = any (p_people) and p.restricted
        ) then 'restricted'
        when exists (
            select 1 from conv_people p
                where p.tenant_id = p_tenant and p.id = any (p_people) and p.blocked_us
        ) then 'blocked'
        when exists (
            select 1 from conv_people p
                where p.tenant_id = p_tenant and p.id = any (p_people)
                  and 'never_reply' = any (p.tags)
        ) then 'opted_out'
        when exists (
            select 1 from conv_drafts d
                where d.tenant_id = p_tenant and d.id = p_draft
                  and d.superseded_at is not null
        ) then 'edited'
        when i.source_erased_at is not null or exists (
            select 1 from conv_drafts d
                where d.tenant_id = p_tenant and d.id = p_draft
                  and d.source_erased_at is not null
        ) then 'erased'
        when exists (
            select 1 from conv_threads t
                where t.tenant_id = p_tenant and t.id = i.conversation_id
                  and t.status = 'blocked'
        ) then 'thread'
        -- Not an end: the send waits for that post's outcome.
        when exists (
            select 1 from conv_opt_out_reports r
                join conv_people p on p.tenant_id = r.tenant_id
                    and p.account_id in (
                        select kazsocial_connections(r.tenant_id, r.account_id))
                    and p.external_user_id = r.external_user_id
                join conv_publications o on o.tenant_id = r.tenant_id
                    and o.account_id in (
                        select kazsocial_connections(r.tenant_id, r.account_id))
                    and o.id = any (r.candidates)
                where p.tenant_id = p_tenant and p.id = any (p_people)
                  and r.reported_at >= now() - interval '30 days'
                  and o.external_id is null
                  and o.state in ('pending', 'outcome_unknown')
        ) then 'stop_pending'
        else ''
    end
    from (select 1) as here
    left join conv_interactions i on i.tenant_id = p_tenant and i.id = p_interaction;
$$;
