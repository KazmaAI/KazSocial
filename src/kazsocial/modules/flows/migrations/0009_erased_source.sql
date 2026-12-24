-- 0009_erased_source: staff hear why a waiting reply will not be sent when its
-- source is erased.
--
-- The erasing closes the approval and empties the draft, and the worker then
-- ends the waiting run as refused. A network deletion can take the run away
-- with its interaction first, so the event is written here, in the erasing
-- transaction. A run whose send is in flight, done or unknown is left to that
-- send. This changes no run, and the event holds no message text.

create function kazsocial_tell_erased_runs()
    returns trigger
    language plpgsql
    as $$
declare
    waiting record;
    held text;
begin
    for waiting in
        select id, answer_id from flow_runs
            where tenant_id = NEW.tenant_id and draft_id = NEW.id
              and status = 'waiting_for_approval'
            for update
    loop
        held := null;
        select kazsocial_effect_state(effect_id) into held from flow_answers
            where tenant_id = NEW.tenant_id and id = waiting.answer_id;
        if held in ('pending', 'running', 'done', 'unknown', 'reconciled_done') then
            continue;
        end if;
        perform kazsocial_append_event(
            NEW.tenant_id, gen_random_uuid(), 'flows.run_refused', 'flow_run',
            waiting.id::text,
            jsonb_build_object(
                'reason_en', 'The source of this reply was erased, so it is not sent.',
                'reason_ar', 'مُحي مصدر هذا الرد، فلن يُرسل.',
                'run_id', waiting.id, 'effect_id', null));
    end loop;
    return NEW;
end;
$$;

create trigger conv_drafts_tell_erased
    after update of source_erased_at on conv_drafts
    for each row when (OLD.source_erased_at is null and NEW.source_erased_at is not null)
    execute function kazsocial_tell_erased_runs();
