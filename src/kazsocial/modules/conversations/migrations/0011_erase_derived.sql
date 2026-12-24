-- Text made from a person's words goes when the words go.
--
-- The source is gone when its network deleted it or its author, when the row
-- or the person is removed, when the right to keep a private text ends, and
-- when the person opts out. A draft of a gone source is never sent: it is
-- marked, and discarded while unsent. Its text is blanked unless a legal hold
-- keeps it; a network's own deletion ignores holds. The rows, their numbers,
-- times and digests stay as proof. Higher modules act on the two marks
-- (conv_interactions.source_erased_at, conv_drafts.source_erased_at).

alter table conv_interactions add column source_erased_at timestamptz;
alter table conv_drafts
    add column source_erased_at timestamptz,
    add column source_erased_cause text
        check (source_erased_cause in ('deleted', 'expired', 'opt_out'));
create index conv_drafts_reply_idx on conv_drafts (tenant_id, in_reply_to_id);

create function kazsocial_draft_subject_digest(p_tenant uuid, p_draft uuid)
    returns bytea
    language sql
    stable
    as $$
    select p.subject_key_hash
    from conv_drafts d
    join conv_interactions i on i.tenant_id = d.tenant_id and i.id = d.in_reply_to_id
    join conv_people p on p.tenant_id = i.tenant_id and p.id = i.person_id
    where d.tenant_id = p_tenant and d.id = p_draft;
$$;

-- The drafts made from one interaction: the replies to it, and a private
-- conversation's drafts that name no single message.
create function kazsocial_erase_drafts(p_tenant uuid, p_interaction uuid, p_cause text)
    returns void
    language plpgsql
    as $$
declare
    item record;
    ids uuid[];
begin
    select id, person_id, conversation_id, visibility into item
    from conv_interactions where tenant_id = p_tenant and id = p_interaction;
    if not found then
        return;
    end if;
    select array_agg(d.id) into ids
    from conv_drafts d
    where d.tenant_id = p_tenant
      and (d.in_reply_to_id = item.id
           or (item.visibility = 'private' and d.in_reply_to_id is null
               and d.conversation_id = item.conversation_id));
    if ids is null then
        return;
    end if;
    update conv_drafts
        set source_erased_at = coalesce(source_erased_at, now()),
            source_erased_cause = case when p_cause = 'deleted' then p_cause
                                       else coalesce(source_erased_cause, p_cause) end,
            state = case when state in ('published', 'rejected', 'discarded') then state
                         else 'discarded' end
        where tenant_id = p_tenant and id = any (ids);
    if p_cause <> 'deleted' and kazsocial_legal_hold_keeps(
            p_tenant, 'drafts', kazsocial_person_digest(p_tenant, item.person_id)) then
        return;
    end if;
    update conv_draft_versions
        set text = '', note = '', extras = '{}'::jsonb
        where tenant_id = p_tenant and draft_id = any (ids)
          and (text <> '' or note <> '' or extras <> '{}'::jsonb);
    update conv_publications set detail = ''
        where tenant_id = p_tenant and draft_id = any (ids) and detail <> '';
end;
$$;

create function kazsocial_erase_derived(p_tenant uuid, p_interaction uuid, p_cause text)
    returns void
    language plpgsql
    as $$
begin
    perform kazsocial_erase_drafts(p_tenant, p_interaction, p_cause);
    if p_cause = 'deleted' then
        update conv_inbox_items set labels = '{}'
            where tenant_id = p_tenant and interaction_id = p_interaction and labels <> '{}';
    end if;
    update conv_interactions set source_erased_at = now()
        where tenant_id = p_tenant and id = p_interaction and source_erased_at is null;
end;
$$;

-- A network deletion, of the content or of its author.
create function kazsocial_erase_after_network_deletion()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_erase_derived(NEW.tenant_id, NEW.id, 'deleted');
    return NEW;
end;
$$;

create trigger conv_interactions_erase_derived
    after update on conv_interactions
    for each row
    when (OLD.deleted_on_network_at is null and NEW.deleted_on_network_at is not null)
    execute function kazsocial_erase_after_network_deletion();

create function kazsocial_erase_before_interaction_delete()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_erase_drafts(OLD.tenant_id, OLD.id, 'deleted');
    return OLD;
end;
$$;

create trigger conv_interactions_delete_derived
    before delete on conv_interactions
    for each row execute function kazsocial_erase_before_interaction_delete();

create function kazsocial_erase_before_person_delete()
    returns trigger
    language plpgsql
    as $$
declare
    item uuid;
begin
    for item in select id from conv_interactions
            where tenant_id = OLD.tenant_id and person_id = OLD.id loop
        perform kazsocial_erase_derived(OLD.tenant_id, item, 'deleted');
    end loop;
    return OLD;
end;
$$;

create trigger conv_people_zz_erase_derived
    before delete on conv_people
    for each row execute function kazsocial_erase_before_person_delete();

-- An opt-out: nothing more is sent to this person, so nothing made for them
-- and none of their private words is kept.
create function kazsocial_erase_on_opt_out()
    returns trigger
    language plpgsql
    as $$
declare
    item uuid;
begin
    if not ('never_reply' = any (NEW.tags)) then
        return NEW;
    end if;
    if TG_OP = 'UPDATE' and 'never_reply' = any (OLD.tags) then
        return NEW;
    end if;
    for item in select id from conv_interactions
            where tenant_id = NEW.tenant_id and person_id = NEW.id loop
        perform kazsocial_erase_derived(NEW.tenant_id, item, 'opt_out');
    end loop;
    if not kazsocial_legal_hold_keeps(NEW.tenant_id, 'private_messages', NEW.subject_key_hash) then
        update conv_interactions set text = ''
            where tenant_id = NEW.tenant_id and person_id = NEW.id
              and visibility = 'private' and text <> '';
    end if;
    return NEW;
end;
$$;

create trigger conv_people_opt_out_erases
    after insert or update of tags on conv_people
    for each row execute function kazsocial_erase_on_opt_out();

-- A consent withdrawn, refused or removed, and a key that no longer matches.
create function kazsocial_erase_after_consent()
    returns trigger
    language plpgsql
    as $$
declare
    item record;
begin
    for item in select id, consent_record_id, person_id from conv_interactions
            where tenant_id = OLD.tenant_id and consent_record_id = OLD.id
              and visibility = 'private' loop
        if TG_OP = 'DELETE' or not kazsocial_private_text_consented(
                OLD.tenant_id, item.consent_record_id,
                kazsocial_person_digest(OLD.tenant_id, item.person_id)) then
            perform kazsocial_erase_derived(OLD.tenant_id, item.id, 'expired');
        end if;
    end loop;
    if TG_OP = 'DELETE' then
        return OLD;
    end if;
    return NEW;
end;
$$;

create trigger consent_records_erase_derived
    after update of granted, withdrawn_at, purpose, subject_kind, subject_key_hash
    on consent_records
    for each row execute function kazsocial_erase_after_consent();

create trigger consent_records_delete_erase_derived
    before delete on consent_records
    for each row execute function kazsocial_erase_after_consent();

create function kazsocial_erase_after_digest_change()
    returns trigger
    language plpgsql
    as $$
declare
    item record;
begin
    for item in select id, consent_record_id from conv_interactions
            where tenant_id = NEW.tenant_id and person_id = NEW.id and visibility = 'private'
              and consent_record_id is not null
              and (text_expires_at is null or text_expires_at <= now()) loop
        if not kazsocial_private_text_consented(
                NEW.tenant_id, item.consent_record_id, NEW.subject_key_hash) then
            perform kazsocial_erase_derived(NEW.tenant_id, item.id, 'expired');
        end if;
    end loop;
    return NEW;
end;
$$;

create trigger conv_people_zz_digest_derived
    after update of subject_key_hash on conv_people
    for each row when (OLD.subject_key_hash is distinct from NEW.subject_key_hash)
    execute function kazsocial_erase_after_digest_change();

-- Expiry. A handled reply already emptied the source, so the mark and the
-- drafts are what say there is still something to clear. A draft kept by a
-- hold is cleared by a later run, after the hold ends.
create function kazsocial_erase_expired_derived(p_tenant uuid, p_interaction uuid default null)
    returns void
    language plpgsql
    as $$
declare
    item uuid;
begin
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
end;
$$;

create or replace function kazsocial_clear_expired_private_text(p_tenant uuid)
    returns integer
    language plpgsql
    as $$
declare
    cleared integer;
begin
    update conv_interactions
        set text = ''
        where tenant_id = p_tenant
          and visibility = 'private'
          and text <> ''
          and text_expires_at is not null
          and text_expires_at <= now()
          and not kazsocial_private_text_consented(
              tenant_id, consent_record_id,
              kazsocial_person_digest(tenant_id, person_id));
    get diagnostics cleared = row_count;
    perform kazsocial_erase_expired_derived(p_tenant);
    return cleared;
end;
$$;

create or replace function kazsocial_read_interaction_text(p_tenant uuid, p_interaction uuid)
    returns void
    language plpgsql
    as $$
begin
    update conv_interactions
        set text = ''
        where tenant_id = p_tenant
          and id = p_interaction
          and visibility = 'private'
          and text <> ''
          and text_expires_at is not null
          and text_expires_at <= now()
          and not kazsocial_private_text_consented(
              tenant_id, consent_record_id,
              kazsocial_person_digest(tenant_id, person_id));
    perform kazsocial_erase_expired_derived(p_tenant, p_interaction);
end;
$$;

-- No new words are written from a gone source. The row is kept without them,
-- and the draft is marked, so the send that follows is refused by the checks
-- that already refuse it. Raising here would end a flow run in a database error.
create function kazsocial_guard_derived_text()
    returns trigger
    language plpgsql
    as $$
declare
    draft record;
    cause text;
begin
    if NEW.text = '' and NEW.note = '' then
        return NEW;
    end if;
    select source_erased_at, in_reply_to_id into draft
    from conv_drafts where tenant_id = NEW.tenant_id and id = NEW.draft_id;
    if draft.source_erased_at is not null then
        if TG_OP = 'UPDATE' and NEW.text is not distinct from OLD.text
                and NEW.note is not distinct from OLD.note then
            return NEW;
        end if;
    else
        if TG_OP = 'UPDATE' then
            return NEW;
        end if;
        select case when i.deleted_on_network_at is not null then 'deleted'
                    else 'expired' end into cause
        from conv_interactions i
        where i.tenant_id = NEW.tenant_id and i.id = draft.in_reply_to_id
          and (i.deleted_on_network_at is not null
               or i.source_erased_at is not null
               or (i.visibility = 'private' and i.text_expires_at <= now()
                   and not kazsocial_private_text_consented(
                       i.tenant_id, i.consent_record_id,
                       kazsocial_person_digest(i.tenant_id, i.person_id))));
        if cause is null then
            return NEW;
        end if;
        update conv_drafts set source_erased_at = now(), source_erased_cause = cause
        where tenant_id = NEW.tenant_id and id = NEW.draft_id;
    end if;
    NEW.text := '';
    NEW.note := '';
    NEW.extras := '{}'::jsonb;
    return NEW;
end;
$$;

create trigger conv_draft_versions_source
    before insert or update on conv_draft_versions
    for each row execute function kazsocial_guard_derived_text();
