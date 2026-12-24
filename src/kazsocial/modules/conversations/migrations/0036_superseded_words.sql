-- 0036_superseded_words: a draft written for words that were edited keeps none
-- of them.
--
-- The edit replaced the stored words. What was drafted from the old ones is a
-- copy of them, and goes too, whatever a legal hold keeps: the change was the
-- network's, as a deletion is. Who decided what stays, without the words.

-- For a module that stores a copy of a draft's words: whether they are gone,
-- holding the row until that copy is stored.
create function kazsocial_draft_words_gone(p_tenant uuid, p_draft uuid)
    returns boolean
    language sql
    as $$
    select source_erased_at is not null or superseded_at is not null
    from conv_drafts where tenant_id = p_tenant and id = p_draft
    for share
$$;

create function kazsocial_clear_superseded_draft()
    returns trigger
    language plpgsql
    as $$
begin
    update conv_draft_versions
        set text = '', note = '', extras = '{}'::jsonb
        where tenant_id = NEW.tenant_id and draft_id = NEW.id
          and (text <> '' or note <> '' or extras <> '{}'::jsonb);
    update conv_publications set detail = ''
        where tenant_id = NEW.tenant_id and draft_id = NEW.id and detail <> '';
    return NEW;
end;
$$;

create trigger conv_drafts_clear_superseded
    after update of superseded_at on conv_drafts
    for each row when (OLD.superseded_at is null and NEW.superseded_at is not null)
    execute function kazsocial_clear_superseded_draft();

-- A version written after the edit, or one that is itself what shows the draft
-- answers old words, is stored without them.
create function kazsocial_blank_superseded_version()
    returns trigger
    language plpgsql
    as $$
begin
    if exists (
        select 1 from conv_drafts d
        where d.tenant_id = NEW.tenant_id and d.id = NEW.draft_id
          and d.superseded_at is not null
    ) then
        NEW.text := '';
        NEW.note := '';
        NEW.extras := '{}'::jsonb;
    end if;
    return NEW;
end;
$$;

-- After conv_draft_versions_revision, which may supersede the draft itself.
create trigger conv_draft_versions_zz_superseded
    before insert or update of text, note, extras on conv_draft_versions
    for each row execute function kazsocial_blank_superseded_version();
