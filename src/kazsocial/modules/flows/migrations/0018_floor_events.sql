-- 0018_floor_events: what staff were told of a floor keeps no floor's words.
--
-- Found by the run the event names and that run's decision. An event with no
-- such run is left: nothing is installed yet that could hold one.
update domain_events e
    set payload = e.payload || jsonb_build_object(
        'reason_en', 'A network floor refused this.',
        'reason_ar', 'رفضت قاعدة الشبكة هذا.')
    from flow_runs r
    where e.event_type = 'flows.run_refused'
      and r.tenant_id = e.tenant_id and r.id::text = e.payload->>'run_id'
      and kazsocial_floor_decision(r.tenant_id, r.decision_id);
