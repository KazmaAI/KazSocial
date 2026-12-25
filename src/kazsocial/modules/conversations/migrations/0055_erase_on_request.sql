-- Erasing a person at their request takes the path a network's deletion takes: the same tombstone of
-- each message, so drafts, cards, agent and escalation text, reply tokens and kept copies go with it.
-- It has its own cause, so that a legal hold still keeps what it keeps. The person is not deleted:
-- they may write again, a new message is stored, and the opt-out stands.

alter table conv_drafts drop constraint conv_drafts_source_erased_cause_check;
alter table conv_drafts add constraint conv_drafts_source_erased_cause_check
    check (source_erased_cause in ('deleted', 'removed', 'expired', 'opt_out', 'requested'));

-- Asked to be erased while a hold kept the message: it goes when the hold ends.
alter table conv_interactions add column erase_requested_at timestamptz;

create or replace function kazsocial_erase_after_network_deletion()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_erase_derived(NEW.tenant_id, NEW.id,
        coalesce(nullif(current_setting('kazsocial.erasure_cause', true), ''), 'deleted'));
    return NEW;
end;
$$;

create function kazsocial_subject_people(p_tenant uuid, p_network text, p_external text)
    returns setof uuid
    language sql
    stable
    as $$
    select id from conv_people
    where tenant_id = p_tenant and network = p_network and external_user_id = p_external
$$;

-- What a person's words reach: their messages, the drafts made from them and the versions of those,
-- each with the person's row and the class a legal hold names it by.
create function kazsocial_subject_items(p_tenant uuid, p_network text, p_external text)
    returns table (kind text, id uuid, person_id uuid, hold_class text)
    language sql
    stable
    as $$
    with m as (
        select i.id, i.person_id, i.visibility, i.conversation_id from conv_interactions i
        where i.tenant_id = p_tenant
          and i.person_id in (select kazsocial_subject_people(p_tenant, p_network, p_external))
    ), d as (
        select d.id, m.person_id from m
        join conv_drafts d on d.tenant_id = p_tenant
            and (d.in_reply_to_id = m.id
                 or (m.visibility = 'private' and d.in_reply_to_id is null
                     and d.conversation_id = m.conversation_id))
    )
    select 'interaction'::text, m.id, m.person_id,
        case when m.visibility = 'private' then 'private_messages' else 'network_content' end
        from m
    union
    select 'draft'::text, d.id, d.person_id, 'drafts'::text from d
    union
    select 'draft_version'::text, v.id, d.person_id, 'drafts'::text from d
        join conv_draft_versions v on v.tenant_id = p_tenant and v.draft_id = d.id
$$;

create function kazsocial_message_subject_digest(p_tenant uuid, p_account uuid, p_external text)
    returns bytea
    language sql
    stable
    as $$
    select kazsocial_person_digest(p_tenant, person_id) from conv_interactions
    where tenant_id = p_tenant and account_id = p_account and external_id = p_external
      and person_id is not null
    limit 1
$$;

-- True inside an erasure on request when a hold on p_class keeps what hangs on this message. Higher
-- modules ask it before their own deletion of a tombstoned message.
create function kazsocial_requested_held(
    p_tenant uuid, p_account uuid, p_external text, p_class text)
    returns boolean
    language sql
    stable
    as $$
    select coalesce(current_setting('kazsocial.erasure_cause', true) = 'requested'
        and kazsocial_legal_hold_keeps(p_tenant, p_class,
            kazsocial_message_subject_digest(p_tenant, p_account, p_external)), false)
$$;

-- One person's words. Returns how many messages went and how many a hold kept.
create function kazsocial_erase_on_request(p_tenant uuid, p_person uuid)
    returns table (done integer, kept integer)
    language plpgsql
    as $$
declare
    person record;
    item record;
    digest bytea;
    v_done integer := 0;
    v_kept integer := 0;
begin
    select account_id, external_user_id into person from conv_people
        where tenant_id = p_tenant and id = p_person;
    if not found then
        return query select 0, 0;
        return;
    end if;
    -- The order of locks of 0049: the account, the ids, the rows.
    perform 1 from conv_accounts where tenant_id = p_tenant and id = person.account_id for share;
    perform kazsocial_hold_ids(p_tenant, person.account_id,
        array(select external_id from conv_interactions
              where tenant_id = p_tenant and person_id = p_person and external_id <> ''),
        array[person.external_user_id]);
    digest := kazsocial_person_digest(p_tenant, p_person);
    perform set_config('kazsocial.erasure_cause', 'requested', true);
    update conv_intake_work
        set status = 'cancelled', claimed_at = null, claim_token = null, claim_expires_at = null,
            next_attempt_at = null, last_error = 'erased at the person''s request'
        where tenant_id = p_tenant and status in ('pending', 'claimed', 'failed')
          and interaction_id in (select id from conv_interactions
                                 where tenant_id = p_tenant and person_id = p_person);
    for item in
        select id, account_id, external_id, visibility from conv_interactions
        where tenant_id = p_tenant and person_id = p_person and deleted_on_network_at is null
        order by id
        for update
    loop
        if kazsocial_legal_hold_keeps(p_tenant,
                case when item.visibility = 'private' then 'private_messages'
                     else 'network_content' end, digest) then
            -- The message stays. What was made from it goes by each class's own hold.
            update conv_interactions set erase_requested_at = coalesce(erase_requested_at, now())
                where tenant_id = p_tenant and id = item.id;
            perform kazsocial_erase_derived(p_tenant, item.id, 'requested');
            v_kept := v_kept + 1;
        else
            if item.external_id <> '' then
                perform kazsocial_note_deletion(p_tenant, item.account_id, item.external_id,
                    'content', 'deleted', now(), null);
            end if;
            -- A tombstone already there, or a message with no id, marks nothing by itself.
            update conv_interactions set text = '', deleted_on_network_at = now()
                where tenant_id = p_tenant and id = item.id and deleted_on_network_at is null;
            v_done := v_done + 1;
        end if;
    end loop;
    if not kazsocial_legal_hold_keeps(p_tenant, 'network_content', digest) then
        delete from conv_handles where tenant_id = p_tenant and person_id = p_person;
        update conv_people
            set handle = '', display_name = '', language = null, followers = null
            where tenant_id = p_tenant and id = p_person;
    end if;
    perform set_config('kazsocial.erasure_cause', '', true);
    return query select v_done, v_kept;
end;
$$;

-- A hold that ended: what was asked to be erased while it stood goes now.
create function kazsocial_erase_requested_after_release(
    p_tenant uuid, p_interaction uuid default null)
    returns void
    language plpgsql
    as $$
declare
    item record;
begin
    for item in
        select i.id, i.account_id, i.external_id, i.visibility, i.person_id
        from conv_interactions i
        where i.tenant_id = p_tenant
          and (p_interaction is null or i.id = p_interaction)
          and i.erase_requested_at is not null
          and i.deleted_on_network_at is null
          and not kazsocial_legal_hold_keeps(p_tenant,
              case when i.visibility = 'private' then 'private_messages'
                   else 'network_content' end,
              kazsocial_person_digest(p_tenant, i.person_id))
    loop
        perform set_config('kazsocial.erasure_cause', 'requested', true);
        if item.external_id <> '' then
            perform kazsocial_note_deletion(p_tenant, item.account_id, item.external_id,
                'content', 'deleted', now(), null);
        end if;
        update conv_interactions set text = '', deleted_on_network_at = now()
            where tenant_id = p_tenant and id = item.id and deleted_on_network_at is null;
        perform set_config('kazsocial.erasure_cause', '', true);
    end loop;
end;
$$;

create or replace function kazsocial_erase_expired_derived(p_tenant uuid, p_interaction uuid default null)
    returns void
    language plpgsql
    as $$
declare
    item uuid;
begin
    perform kazsocial_erase_requested_after_release(p_tenant, p_interaction);
    for item in
        select i.id from conv_interactions i
        where i.tenant_id = p_tenant
          and (p_interaction is null or i.id = p_interaction)
          and i.visibility = 'private'
          and i.text_expires_at is not null
          and i.text_expires_at <= now()
          and not kazsocial_private_text_consented(
              i.tenant_id, i.consent_record_id,
              kazsocial_person_digest(i.tenant_id, i.person_id))
          and (i.source_erased_at is null or exists (
              select 1 from conv_drafts d
              join conv_draft_versions v on v.tenant_id = d.tenant_id and v.draft_id = d.id
              where d.tenant_id = i.tenant_id and d.in_reply_to_id = i.id and v.text <> ''))
    loop
        perform kazsocial_erase_derived(p_tenant, item, 'expired');
    end loop;
    perform kazsocial_erase_after_release(p_tenant, p_interaction);
end;
$$;
