-- 0031_floor_titles: no floor's own words are kept, about any message.
--
-- The code stores a floor's declared title. What is already stored is cleared
-- here, so the triggers of 0030 have nothing left to clear.

drop trigger conv_interactions_floor_words on conv_interactions;
drop trigger conv_interactions_floor_words_gone on conv_interactions;
drop function kazsocial_clear_floor_words();

-- The staff events first: they are found by the floor's id, which stays, and by
-- the words the decision still has.
update domain_events e
    set payload = e.payload || jsonb_build_object(
        'reason_en', 'A network floor refused this.' || coalesce((
            select ' [' || f.id || ']'
            from governor_decisions d, unnest(d.floor_ids) as f (id)
            where d.tenant_id = e.tenant_id and d.step = 'network_floor'
              and position('[' || f.id || ']' in coalesce(e.payload->>'reason_en', '')) > 0
            limit 1), ''),
        'reason_ar', 'رفضت قاعدة الشبكة هذا.' || coalesce((
            select ' [' || f.id || ']'
            from governor_decisions d, unnest(d.floor_ids) as f (id)
            where d.tenant_id = e.tenant_id and d.step = 'network_floor'
              and position('[' || f.id || ']' in coalesce(e.payload->>'reason_ar', '')) > 0
            limit 1), ''))
    where e.event_type = 'flows.run_refused'
      and exists (
        select 1 from governor_decisions d
        where d.tenant_id = e.tenant_id and d.step = 'network_floor' and d.floor_ids <> '{}'
          and (exists (
                select 1 from unnest(d.floor_ids) as f (id)
                where position('[' || f.id || ']' in coalesce(e.payload->>'reason_en', '')) > 0)
            -- Compared without spaces and ids: a reason is split at its first
            -- Arabic letter, and an id is put after each half.
            or (regexp_replace(coalesce(d.reason_en, ''), '\s', '', 'g') <> '' and position(
                    regexp_replace(d.reason_en, '\s', '', 'g') in regexp_replace(
                        regexp_replace(
                            coalesce(e.payload->>'reason_en', '')
                            || coalesce(e.payload->>'reason_ar', ''),
                            '\[[A-Za-z0-9_.]+\]', '', 'g'), '\s', '', 'g')) > 0)
            or (regexp_replace(coalesce(d.reason_ar, ''), '\s', '', 'g') <> '' and position(
                    regexp_replace(d.reason_ar, '\s', '', 'g') in regexp_replace(
                        regexp_replace(
                            coalesce(e.payload->>'reason_en', '')
                            || coalesce(e.payload->>'reason_ar', ''),
                            '\[[A-Za-z0-9_.]+\]', '', 'g'), '\s', '', 'g')) > 0)));

update governor_decisions
    set reason_en = 'A network floor refused this.', reason_ar = 'رفضت قاعدة الشبكة هذا.'
    where step = 'network_floor' and floor_ids <> '{}' and reason_en is not null;
