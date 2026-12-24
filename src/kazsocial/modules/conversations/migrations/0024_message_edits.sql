-- 0024_message_edits: a person changed a message they had sent.
--
-- The stored words are replaced and their revision goes up. Everything drafted
-- for the old words is superseded and is never sent. The waiting work runs
-- again; work already claimed runs again when its claim ends, not beside it.

alter table conv_interactions add column edited_at timestamptz;
alter table conv_interactions add column revision integer not null default 0;
alter table conv_draft_versions add column source_revision integer;
alter table conv_drafts add column superseded_at timestamptz;
alter table conv_intake_work add column again boolean not null default false;

-- A version names the revision of the words it was written from; a later one
-- keeps its draft's. A draft written from words that changed while it was being
-- written is superseded as it arrives.
create function kazsocial_version_answers_live_words()
    returns trigger
    language plpgsql
    as $$
declare
    live integer;
begin
    select i.revision into live from conv_drafts d
        join conv_interactions i
          on i.tenant_id = d.tenant_id and i.id = d.in_reply_to_id
        where d.tenant_id = NEW.tenant_id and d.id = NEW.draft_id
        for share of i;
    if not found then
        return NEW;
    end if;
    if NEW.source_revision is null then
        NEW.source_revision := coalesce((
            select max(v.source_revision) from conv_draft_versions v
                where v.tenant_id = NEW.tenant_id and v.draft_id = NEW.draft_id
        ), live);
    end if;
    if NEW.source_revision < live then
        update conv_drafts set superseded_at = now(), state = 'discarded'
            where tenant_id = NEW.tenant_id and id = NEW.draft_id and superseded_at is null;
    end if;
    return NEW;
end;
$$;

create trigger conv_draft_versions_revision
    before insert on conv_draft_versions
    for each row execute function kazsocial_version_answers_live_words();

-- For a module that stores work on a draft: when it was superseded, holding
-- the row until that work is stored.
create function kazsocial_draft_superseded(p_tenant uuid, p_draft uuid)
    returns timestamptz
    language sql
    as $$
    select superseded_at from conv_drafts
        where tenant_id = p_tenant and id = p_draft
        for share
$$;

-- The handoff also reads whether the draft answered words that have changed.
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
        else ''
    end
    from (select 1) as here
    left join conv_interactions i on i.tenant_id = p_tenant and i.id = p_interaction;
$$;
