-- 0021_dispatch_revoked: what ended the right to send, read at the handoff.
--
-- The last read before a reply goes to its platform. One statement, so the
-- organisation, the message, the draft, the recipient and the thread are all
-- seen as of one moment. Empty means nothing that has committed forbids it. No
-- lock is taken: none may be held across the platform call.

create function kazsocial_dispatch_revoked(
    p_tenant uuid, p_interaction uuid, p_draft uuid, p_people uuid[]
) returns text
language sql
stable
as $$
    select case
        when not kazsocial_tenant_active(p_tenant) then 'suspended'
        when i.id is null or i.deleted_on_network_at is not null then 'deleted'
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
        else ''
    end
    from (select 1) as here
    left join conv_interactions i on i.tenant_id = p_tenant and i.id = p_interaction;
$$;
