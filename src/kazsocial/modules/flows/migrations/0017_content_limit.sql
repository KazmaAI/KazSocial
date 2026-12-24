-- 0017_content_limit: staff hear that a reply ended because its message was
-- kept longer than the platform allows (conversations 0042).

create or replace function kazsocial_tell_erased_runs()
    returns trigger
    language plpgsql
    as $$
declare
    waiting record;
    held text;
    reason_en text := 'The source of this reply was erased, so it is not sent.';
    reason_ar text := 'مُحي مصدر هذا الرد، فلن يُرسل.';
begin
    if current_setting('kazsocial.content_limit', true) = 'on' then
        reason_en := 'The message was kept longer than its platform allows, so the reply is not sent.';
        reason_ar := 'حُفظت الرسالة أطول مما تسمح به منصتها، فلن يُرسل الرد.';
    end if;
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
                'reason_en', reason_en, 'reason_ar', reason_ar,
                'run_id', waiting.id, 'effect_id', null));
    end loop;
    return NEW;
end;
$$;

-- A reply that was written and held, as by quiet hours, with no run waiting:
-- its work is cancelled, and staff are told here.
create function kazsocial_tell_outkept_work()
    returns trigger
    language plpgsql
    as $$
begin
    if current_setting('kazsocial.content_limit', true) is distinct from 'on'
            or not exists (
                select 1 from conv_drafts
                where tenant_id = NEW.tenant_id and in_reply_to_id = NEW.interaction_id
                  and state not in ('published', 'rejected', 'discarded'))
            or exists (
                select 1 from flow_runs
                where tenant_id = NEW.tenant_id and interaction_id = NEW.interaction_id
                  and status = 'waiting_for_approval') then
        return NEW;
    end if;
    perform kazsocial_append_event(
        NEW.tenant_id, gen_random_uuid(), 'flows.run_refused', 'interaction',
        NEW.interaction_id::text,
        jsonb_build_object(
            'reason_en', 'The message was kept longer than its platform allows, so the reply is not sent.',
            'reason_ar', 'حُفظت الرسالة أطول مما تسمح به منصتها، فلن يُرسل الرد.',
            'run_id', null, 'effect_id', null));
    return NEW;
end;
$$;

create trigger conv_intake_work_tell_outkept
    after update of status on conv_intake_work
    for each row when (NEW.status = 'cancelled' and OLD.status is distinct from 'cancelled')
    execute function kazsocial_tell_outkept_work();
