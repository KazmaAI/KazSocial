-- 0040_stop_while_unsettled: a request to stop that waits for a post's outcome
-- holds the last read before a send, and one that can never be matched is
-- honoured.

-- A post can be published and have no id. A kept request (0037) that named it
-- among the posts then on their way can never be matched, and may answer it, so
-- it is applied. The lock is the one intake holds, shared, on the empty id.
create function kazsocial_apply_opt_out_without_id()
    returns trigger
    language plpgsql
    as $$
declare
    asked record;
begin
    perform kazsocial_hold_external(NEW.tenant_id, NEW.account_id, '');
    for asked in
        delete from conv_opt_out_reports
            where tenant_id = NEW.tenant_id and account_id = NEW.account_id
              and NEW.id = any (candidates)
            returning external_user_id, reported_at
    loop
        continue when asked.reported_at < now() - interval '30 days';
        insert into conv_people (id, tenant_id, account_id, network, external_user_id,
                                 handle, display_name, tags, first_seen, last_seen)
            select gen_random_uuid(), NEW.tenant_id, NEW.account_id, a.network,
                   asked.external_user_id, '', '', array['never_reply'],
                   asked.reported_at, asked.reported_at
            from conv_accounts a
            where a.tenant_id = NEW.tenant_id and a.id = NEW.account_id
            on conflict (tenant_id, account_id, external_user_id) do update
                set tags = array_append(conv_people.tags, 'never_reply')
                where not ('never_reply' = any (conv_people.tags));
    end loop;
    return NEW;
end;
$$;

create trigger conv_publications_opt_out_without_id
    after insert or update of state on conv_publications
    for each row when (NEW.state = 'published' and NEW.external_id is null)
    execute function kazsocial_apply_opt_out_without_id();

-- The handoff also reads a request to stop that still waits for an outcome.
create or replace function kazsocial_dispatch_revoked(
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
                    and p.account_id = r.account_id
                    and p.external_user_id = r.external_user_id
                join conv_publications o on o.tenant_id = r.tenant_id
                    and o.account_id = r.account_id and o.id = any (r.candidates)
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
