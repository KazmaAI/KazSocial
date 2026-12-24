-- 0030_floor_words: a floor's own words may quote the message it refused.
--
-- About a private message they are never stored: the code keeps the floor's
-- declared title. What is already stored is cleared here. About a public one
-- they stay, and go when the words of the message go: deleted, erased, edited,
-- or the interaction removed.

-- The staff events first: they are found by the words the decision still has.
update domain_events e
    set payload = e.payload || jsonb_build_object(
        'reason_en', 'A network floor refused this.',
        'reason_ar', 'رفضت قاعدة الشبكة هذا.')
    from governor_decisions d
    where e.tenant_id = d.tenant_id and e.event_type = 'flows.run_refused'
      and d.step = 'network_floor' and d.floor_ids <> '{}'
      and not exists (select 1 from public_actions a
                      where a.action_id = d.action and a.visibility = 'public')
      and ((d.reason_en <> '' and position(
                regexp_replace(d.reason_en, '\s', '', 'g') in regexp_replace(
                    coalesce(e.payload->>'reason_en', '')
                    || coalesce(e.payload->>'reason_ar', ''), '\s', '', 'g')) > 0)
        or (d.reason_ar <> '' and position(
                regexp_replace(d.reason_ar, '\s', '', 'g') in regexp_replace(
                    coalesce(e.payload->>'reason_en', '')
                    || coalesce(e.payload->>'reason_ar', ''), '\s', '', 'g')) > 0));

update governor_decisions d
    set reason_en = 'A network floor refused this.', reason_ar = 'رفضت قاعدة الشبكة هذا.'
    where d.step = 'network_floor' and d.floor_ids <> '{}'
      and not exists (select 1 from public_actions a
                      where a.action_id = d.action and a.visibility = 'public');

create function kazsocial_clear_floor_words()
    returns trigger
    language plpgsql
    as $$
begin
    update domain_events e
        set payload = e.payload || jsonb_build_object(
            'reason_en', 'A network floor refused this.',
            'reason_ar', 'رفضت قاعدة الشبكة هذا.')
        from governor_decisions d
        where d.tenant_id = OLD.tenant_id and d.interaction_id = OLD.id
          and d.step = 'network_floor' and d.floor_ids <> '{}'
          and e.tenant_id = d.tenant_id and e.event_type = 'flows.run_refused'
          and ((d.reason_en <> '' and position(
                    regexp_replace(d.reason_en, '\s', '', 'g') in regexp_replace(
                        coalesce(e.payload->>'reason_en', '')
                        || coalesce(e.payload->>'reason_ar', ''), '\s', '', 'g')) > 0)
            or (d.reason_ar <> '' and position(
                    regexp_replace(d.reason_ar, '\s', '', 'g') in regexp_replace(
                        coalesce(e.payload->>'reason_en', '')
                        || coalesce(e.payload->>'reason_ar', ''), '\s', '', 'g')) > 0));
    update governor_decisions
        set reason_en = 'A network floor refused this.', reason_ar = 'رفضت قاعدة الشبكة هذا.'
        where tenant_id = OLD.tenant_id and interaction_id = OLD.id
          and step = 'network_floor' and floor_ids <> '{}';
    if TG_OP = 'DELETE' then
        return OLD;
    end if;
    return NEW;
end;
$$;

create trigger conv_interactions_floor_words
    after update on conv_interactions
    for each row when (
        (OLD.deleted_on_network_at is null and NEW.deleted_on_network_at is not null)
        or (OLD.source_erased_at is null and NEW.source_erased_at is not null)
        or NEW.revision is distinct from OLD.revision)
    execute function kazsocial_clear_floor_words();

-- Before the row goes: the decision still names it.
create trigger conv_interactions_floor_words_gone
    before delete on conv_interactions
    for each row execute function kazsocial_clear_floor_words();
