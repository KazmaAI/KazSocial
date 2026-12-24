-- 0012_edited_message: a waiting reply to words that have changed is ended.
--
-- The run is refused and its answer slot is freed, so the new words can be
-- answered. A run whose send is in flight, done or unknown is left to that
-- send. Staff are told, without message text. No run is stored as waiting on
-- a draft that is already superseded.

create function kazsocial_end_superseded_runs()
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
        update flow_runs set status = 'refused', answer_id = null
            where tenant_id = NEW.tenant_id and id = waiting.id;
        delete from flow_answers as answer
            where answer.tenant_id = NEW.tenant_id and answer.id = waiting.answer_id
              and not exists (
                  select 1 from flow_runs as other where other.answer_id = answer.id);
        perform kazsocial_append_event(
            NEW.tenant_id, gen_random_uuid(), 'flows.run_refused', 'flow_run',
            waiting.id::text,
            jsonb_build_object(
                'reason_en', 'The message was edited, so the reply that was waiting is not sent.',
                'reason_ar', 'عُدّلت الرسالة، فلن يُرسل الرد الذي كان ينتظر.',
                'run_id', waiting.id, 'effect_id', null));
    end loop;
    return NEW;
end;
$$;

create trigger conv_drafts_end_superseded
    after update of superseded_at on conv_drafts
    for each row when (OLD.superseded_at is null and NEW.superseded_at is not null)
    execute function kazsocial_end_superseded_runs();

create function kazsocial_refuse_run_on_superseded()
    returns trigger
    language plpgsql
    as $$
begin
    if kazsocial_draft_superseded(NEW.tenant_id, NEW.draft_id) is not null then
        raise exception 'the message was edited. عُدّلت الرسالة.'
            using errcode = 'check_violation';
    end if;
    return NEW;
end;
$$;

create trigger flow_runs_not_superseded
    before insert on flow_runs
    for each row
    when (NEW.draft_id is not null and NEW.status = 'waiting_for_approval')
    execute function kazsocial_refuse_run_on_superseded();
