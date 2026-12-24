-- 0042_erasure_and_limits: erasing a whole account, and a platform's storage limit.
--
-- erase_due_at is set when an account's people are to be erased, and cleared
-- once they are. What was stored by then is erased, also after a crash.
alter table conv_accounts add column erase_due_at timestamptz;

-- True when a reply to this message is written and not yet sent or dropped. A
-- higher module asks with this function. It does not read the table.
create function kazsocial_reply_is_drafted(p_tenant uuid, p_interaction uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_drafts
        where tenant_id = p_tenant and in_reply_to_id = p_interaction
          and state not in ('published', 'rejected', 'discarded'));
$$;

-- Clears up to p_limit messages of one network kept longer than p_age, and what
-- was made from them, then the names of people with no newer message. How long
-- a message was kept is counted from when its row was made. It is the
-- platform's own rule, so no hold keeps a draft's words. The number of
-- messages cleared is returned.
create function kazsocial_clear_old_content(
    p_tenant uuid, p_network text, p_age interval, p_limit integer)
    returns integer
    language plpgsql
    as $$
declare
    edge timestamptz := now() - p_age;
    item uuid;
    done integer := 0;
begin
    -- Says why, to whoever tells staff that a waiting reply ended.
    perform set_config('kazsocial.content_limit', 'on', true);
    for item in
        select i.id from conv_interactions i
        where i.tenant_id = p_tenant and i.network = p_network and i.created_at <= edge
          and i.deleted_on_network_at is null
          and (i.text <> '' or i.source_erased_at is null or exists (
              select 1 from conv_drafts d
              join conv_draft_versions v on v.tenant_id = d.tenant_id and v.draft_id = d.id
              where d.tenant_id = i.tenant_id and d.in_reply_to_id = i.id and v.text <> ''))
        order by i.created_at, i.id
        limit p_limit
        for update of i skip locked
    loop
        update conv_intake_work
            set status = 'cancelled', claimed_at = null, claim_token = null,
                claim_expires_at = null, next_attempt_at = null,
                last_error = 'kept longer than its platform allows'
            where tenant_id = p_tenant and interaction_id = item
              and status in ('pending', 'claimed', 'failed');
        update conv_interactions set text = ''
            where tenant_id = p_tenant and id = item and text <> '';
        perform kazsocial_erase_derived(p_tenant, item, 'deleted');
        done := done + 1;
    end loop;
    delete from conv_handles h using conv_people p
        where h.tenant_id = p_tenant and p.tenant_id = p_tenant and p.id = h.person_id
          and p.network = p_network and p.created_at <= edge
          and not exists (
              select 1 from conv_interactions i
              where i.tenant_id = p_tenant and i.person_id = p.id and i.created_at > edge);
    update conv_people p set handle = '', display_name = ''
        where p.tenant_id = p_tenant and p.network = p_network and p.created_at <= edge
          and (p.handle <> '' or p.display_name <> '')
          and not exists (
              select 1 from conv_interactions i
              where i.tenant_id = p_tenant and i.person_id = p.id and i.created_at > edge);
    perform set_config('kazsocial.content_limit', 'off', true);
    return done;
end;
$$;
