-- 0011_tell_delivery_failed: staff hear of a delivery that failed after the
-- platform accepted it, as they hear of a refused send.
--
-- Written in the transaction that marks the publication, once. The sentence is
-- fixed: the platform's own reason stays on the publication, where erasure
-- reaches it. Nothing here sends again.

create function kazsocial_tell_delivery_failed()
    returns trigger
    language plpgsql
    as $$
declare
    run uuid;
begin
    select id into run from flow_runs
        where tenant_id = NEW.tenant_id and draft_id = NEW.draft_id
        order by created_at desc, id desc limit 1;
    perform kazsocial_append_event(
        NEW.tenant_id, gen_random_uuid(), 'flows.run_refused',
        case when run is null then 'publication' else 'flow_run' end,
        coalesce(run, NEW.id)::text,
        jsonb_build_object(
            'reason_en', 'The platform reports that this message was not delivered. It is not sent again.',
            'reason_ar', 'أفادت المنصة بأن هذه الرسالة لم تُسلَّم. لن تُرسل مرة أخرى.',
            'run_id', run, 'effect_id', NEW.effect_id, 'publication_id', NEW.id));
    return NEW;
end;
$$;

create trigger conv_publications_tell_undelivered
    after update on conv_publications
    for each row when (OLD.delivery_failed_at is null and NEW.delivery_failed_at is not null)
    execute function kazsocial_tell_delivery_failed();

create trigger conv_publications_tell_undelivered_new
    after insert on conv_publications
    for each row when (NEW.delivery_failed_at is not null)
    execute function kazsocial_tell_delivery_failed();
