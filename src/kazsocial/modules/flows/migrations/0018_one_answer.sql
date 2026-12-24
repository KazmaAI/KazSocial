-- 0018_one_answer: one platform message gets one answer, on whichever
-- connection of the account it arrives.
--
-- post_key names the platform message, not the account row (see
-- kazsocial_answer_key in conversations), so this holds across a withdrawn
-- connection and the one made after it.

create unique index flow_answers_message_idx on flow_answers (tenant_id, post_key);

-- A message already answered, or with a reply reserved, on an earlier
-- connection gets no work on the new one.
create function kazsocial_flows_answered_before()
    returns trigger
    language plpgsql
    as $$
begin
    if exists (
        select 1 from flow_answers a
        where a.tenant_id = NEW.tenant_id
          and a.post_key = kazsocial_answer_key(NEW.tenant_id, NEW.interaction_id)
          and a.account_id <> NEW.account_id
    ) then
        NEW.status := 'cancelled';
        NEW.claimed_at := null;
        NEW.claim_token := null;
        NEW.claim_expires_at := null;
        NEW.next_attempt_at := null;
        NEW.last_error := 'answered on an earlier connection';
    end if;
    return NEW;
end;
$$;

create trigger conv_intake_work_answered
    before insert or update of status on conv_intake_work
    for each row when (NEW.status = 'pending')
    execute function kazsocial_flows_answered_before();
