-- 0031_floor_titles: no floor's own words are kept, about any message.
--
-- The code stores a floor's declared title. What is already stored is cleared
-- here, so the triggers of 0030 have nothing left to clear.

drop trigger conv_interactions_floor_words on conv_interactions;
drop trigger conv_interactions_floor_words_gone on conv_interactions;
drop function kazsocial_clear_floor_words();

-- What staff were told is in the events of the flows. They are cleared there
-- (flows 0018), which asks here whether a run's decision was a floor's.
create function kazsocial_floor_decision(p_tenant uuid, p_decision uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from governor_decisions
        where tenant_id = p_tenant and id = p_decision
          and step = 'network_floor' and floor_ids <> '{}')
$$;

update governor_decisions
    set reason_en = 'A network floor refused this.', reason_ar = 'رفضت قاعدة الشبكة هذا.'
    where step = 'network_floor' and floor_ids <> '{}' and reason_en is not null;
