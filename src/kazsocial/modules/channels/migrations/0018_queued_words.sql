-- 0018_queued_words: a send or a notice about a draft keeps no words once the
-- draft's words are gone. Each names its approval request, and the change to the
-- draft that clears cards clears these too, in the same transaction.

alter table channel_outbox add column approval_request_id uuid;
alter table channel_outbox add column source_gone boolean not null default false;
alter table channel_outbox add foreign key (tenant_id, approval_request_id)
    references approval_requests (tenant_id, id) on delete set null (approval_request_id);
create index channel_outbox_request_idx on channel_outbox (tenant_id, approval_request_id);
alter table notifications add column approval_request_id uuid;
alter table notifications add foreign key (tenant_id, approval_request_id)
    references approval_requests (tenant_id, id) on delete set null (approval_request_id);
create index notifications_request_idx on notifications (tenant_id, approval_request_id);

-- A hold on chat_messages keeps the words, as it keeps a card's; the sending
-- ends all the same. A send being made now is only marked: it is cleared when it
-- settles.
create function kazsocial_clear_queued_words()
    returns trigger
    language plpgsql
    as $$
declare
    keep boolean := false;
begin
    if NEW.source_erased_at is null and NEW.superseded_at is null then
        return NEW;
    end if;
    if NEW.source_erased_at is not null and NEW.source_erased_cause <> 'deleted' then
        keep := coalesce(kazsocial_legal_hold_keeps(
            NEW.tenant_id, 'chat_messages',
            kazsocial_draft_subject_digest(NEW.tenant_id, NEW.id)), false);
    end if;
    update channel_outbox set
        source_gone = true,
        status = case when status = 'pending' then 'failed' else status end,
        detail = case when status = 'pending' then 'the words are gone' else detail end,
        payload = case when status = 'sending' or keep then payload else '{}'::jsonb end
        where tenant_id = NEW.tenant_id and approval_request_id in (
            select kazsocial_requests_of_draft(NEW.tenant_id, NEW.id));
    update notifications set
        status = case when status in ('pending', 'held') then 'failed' else status end,
        title_en = case when keep then title_en else event_type end,
        title_ar = case when keep then title_ar else event_type end,
        body_en = case when keep then body_en else '' end,
        body_ar = case when keep then body_ar else '' end,
        data = case when keep then data
                    else data - 'title_en' - 'title_ar' - 'body_en' - 'body_ar' end
        where tenant_id = NEW.tenant_id and approval_request_id in (
            select kazsocial_requests_of_draft(NEW.tenant_id, NEW.id));
    return NEW;
end;
$$;

create trigger conv_drafts_clear_queued_words
    after update of source_erased_at, superseded_at on conv_drafts
    for each row execute function kazsocial_clear_queued_words();

-- Stored after the words were already gone: stored without them, never sent.
create function kazsocial_blank_gone_send()
    returns trigger
    language plpgsql
    as $$
begin
    if kazsocial_draft_words_gone(
            NEW.tenant_id, kazsocial_request_draft(NEW.tenant_id, NEW.approval_request_id)) then
        NEW.source_gone := true;
        NEW.status := 'failed';
        NEW.payload := '{}';
    end if;
    return NEW;
end;
$$;

create trigger channel_outbox_blank_gone
    before insert on channel_outbox
    for each row when (NEW.approval_request_id is not null)
    execute function kazsocial_blank_gone_send();

-- A notice names a request only when there is such a request.
create function kazsocial_existing_request(p_tenant uuid, p_request uuid)
    returns uuid
    language plpgsql
    stable
    as $$
declare
    v_draft uuid;
begin
    v_draft := kazsocial_request_draft(p_tenant, p_request);
    -- Only a request about a draft carries words that may have to go.
    return case when v_draft is null then null else p_request end;
end;
$$;

create function kazsocial_blank_gone_notice()
    returns trigger
    language plpgsql
    as $$
begin
    if kazsocial_draft_words_gone(
            NEW.tenant_id, kazsocial_request_draft(NEW.tenant_id, NEW.approval_request_id)) then
        NEW.status := 'failed';
        NEW.title_en := NEW.event_type;
        NEW.title_ar := NEW.event_type;
        NEW.body_en := '';
        NEW.body_ar := '';
        NEW.data := NEW.data - 'title_en' - 'title_ar' - 'body_en' - 'body_ar';
    end if;
    return NEW;
end;
$$;

create trigger notifications_blank_gone
    before insert on notifications
    for each row when (NEW.approval_request_id is not null)
    execute function kazsocial_blank_gone_notice();

-- Taken before a send is settled, so the draft is locked before the send's row,
-- in the order an erasure takes them.
create function kazsocial_lock_send_source(p_tenant uuid, p_send uuid)
    returns void
    language plpgsql
    as $$
begin
    perform kazsocial_draft_words_gone(
        p_tenant, kazsocial_request_draft(p_tenant, approval_request_id))
        from channel_outbox where tenant_id = p_tenant and id = p_send;
end;
$$;

-- The send has settled. What reached the chat is recorded as a card, so it is
-- cleared and replaced like any other; then words that are gone leave the row,
-- and it is not tried again.
create function kazsocial_settle_send()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.status = 'sent' and NEW.external_id is not null then
        insert into channel_messages (
            id, tenant_id, connection_id, direction, external_chat_id, external_message_id,
            member_id, kind, body, approval_request_id, effect_id, sent_at)
        select gen_random_uuid(), NEW.tenant_id, NEW.connection_id, 'outbound',
               NEW.external_chat_id, part, NEW.member_id, 'card',
               coalesce(OLD.payload ->> 'body', OLD.payload ->> 'text', ''),
               NEW.approval_request_id, NEW.effect_id, now()
        from unnest(string_to_array(NEW.external_id, ',')) as part
        on conflict do nothing;
    end if;
    if NEW.source_gone then
        NEW.payload := '{}';
        if NEW.status = 'pending' then
            NEW.status := 'failed';
        end if;
    end if;
    return NEW;
end;
$$;

create trigger channel_outbox_settle
    before update of status on channel_outbox
    for each row when (OLD.status in ('sending', 'unknown') and NEW.status <> OLD.status
                       and NEW.approval_request_id is not null)
    execute function kazsocial_settle_send();
