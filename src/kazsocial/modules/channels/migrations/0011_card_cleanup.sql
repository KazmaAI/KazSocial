-- 0011_card_cleanup: a card in a staff chat whose words are gone is replaced.
--
-- Clearing the stored card text does not change what the chat app shows. Each
-- card whose stored words go is queued here, in the same transaction, and the
-- desk replaces it through the chat app. The queue holds no words.

create table channel_card_cleanups (
    id uuid primary key default gen_random_uuid(),
    tenant_id uuid not null references tenants (id),
    message_id uuid not null,
    connection_id uuid not null,
    external_chat_id text not null,
    external_message_id text not null,
    queued_at timestamptz not null default now(),
    attempts integer not null default 0,
    next_attempt_at timestamptz not null default now(),
    finished_at timestamptz,
    outcome text check (outcome in ('replaced', 'deleted', 'unreachable', 'gave_up')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, message_id),
    unique (tenant_id, id),
    foreign key (tenant_id, connection_id)
        references channel_connections (tenant_id, id) on delete cascade
);
create index channel_card_cleanups_due_idx on channel_card_cleanups (tenant_id, connection_id, next_attempt_at)
    where finished_at is null;
create trigger channel_card_cleanups_touch before update on channel_card_cleanups
    for each row execute function kazsocial_touch_updated_at();
alter table channel_card_cleanups enable row level security;
alter table channel_card_cleanups force row level security;
create policy channel_card_cleanups_tenant on channel_card_cleanups using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- A card stored after its words were already gone is stored without them.
create function kazsocial_blank_gone_card()
    returns trigger
    language plpgsql
    as $$
begin
    if kazsocial_draft_words_gone(
            NEW.tenant_id, kazsocial_request_draft(NEW.tenant_id, NEW.approval_request_id)) then
        NEW.body := null;
    end if;
    return NEW;
end;
$$;

create trigger channel_messages_blank_gone_card
    before insert on channel_messages
    for each row when (NEW.kind = 'card' and NEW.approval_request_id is not null)
    execute function kazsocial_blank_gone_card();

create function kazsocial_queue_card_cleanup()
    returns trigger
    language plpgsql
    as $$
begin
    insert into channel_card_cleanups
        (tenant_id, message_id, connection_id, external_chat_id, external_message_id)
    values (NEW.tenant_id, NEW.id, NEW.connection_id, NEW.external_chat_id,
            NEW.external_message_id)
    on conflict (tenant_id, message_id) do nothing;
    return NEW;
end;
$$;

create trigger channel_messages_queue_cleanup_insert
    after insert on channel_messages
    for each row when (NEW.kind = 'card' and NEW.direction = 'outbound' and NEW.body is null
                       and NEW.external_message_id is not null)
    execute function kazsocial_queue_card_cleanup();

create trigger channel_messages_queue_cleanup_update
    after update of body on channel_messages
    for each row when (NEW.kind = 'card' and NEW.direction = 'outbound'
                       and OLD.body is not null and NEW.body is null
                       and NEW.external_message_id is not null)
    execute function kazsocial_queue_card_cleanup();

-- An edit: the card shows an answer to words that changed.
create function kazsocial_clear_superseded_cards()
    returns trigger
    language plpgsql
    as $$
begin
    update channel_messages set body = null
        where tenant_id = NEW.tenant_id and body is not null
          and approval_request_id in (
              select kazsocial_requests_of_draft(NEW.tenant_id, NEW.id));
    return NEW;
end;
$$;

create trigger conv_drafts_clear_superseded_cards
    after update of superseded_at on conv_drafts
    for each row when (OLD.superseded_at is null and NEW.superseded_at is not null)
    execute function kazsocial_clear_superseded_cards();
