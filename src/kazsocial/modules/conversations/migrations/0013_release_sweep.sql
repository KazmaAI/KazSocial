-- A hold that was released is followed up by the next expiry run.

-- How many released holds the last clearing of this row already knew of.
alter table conv_interactions add column derived_swept_releases integer not null default 0;
alter table conv_people add column derived_swept_releases integer not null default 0;

-- Run again what a hold stopped. Marking the drafts again runs the higher
-- modules' clearing on them, and the new count runs their clearing on the row.
create function kazsocial_erase_after_release(p_tenant uuid, p_interaction uuid default null)
    returns void
    language plpgsql
    as $$
declare
    releases integer := kazsocial_released_hold_count(p_tenant);
    item record;
begin
    for item in
        select i.id, i.person_id, i.visibility from conv_interactions i
        where i.tenant_id = p_tenant
          and (p_interaction is null or i.id = p_interaction)
          and i.source_erased_at is not null
          and i.deleted_on_network_at is null
          and i.derived_swept_releases <> releases
    loop
        perform kazsocial_erase_derived(p_tenant, item.id, 'expired');
        if item.visibility = 'private' and exists (
                select 1 from conv_people p
                where p.tenant_id = p_tenant and p.id = item.person_id
                  and 'never_reply' = any (p.tags))
           and not kazsocial_legal_hold_keeps(
                p_tenant, 'private_messages',
                kazsocial_person_digest(p_tenant, item.person_id)) then
            update conv_interactions set text = ''
                where tenant_id = p_tenant and id = item.id and text <> '';
        end if;
        update conv_interactions set derived_swept_releases = releases
            where tenant_id = p_tenant and id = item.id;
        update conv_people set derived_swept_releases = releases
            where tenant_id = p_tenant and id = item.person_id
              and derived_swept_releases <> releases;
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
