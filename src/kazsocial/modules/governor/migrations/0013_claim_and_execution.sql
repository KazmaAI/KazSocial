-- 0013_claim_and_execution: a claim is not an execution.
--
-- executed_at means the action ran: the send finished done and the desk
-- marked it sent. A permit's claim of an approved request is a separate,
-- earlier fact, kept in claimed_at. A refused or an unknown send keeps the
-- claim and records no execution, so it is never stored as done.
--
-- Existing rows: before this file, executed_at meant claimed-or-ran, and the
-- two cannot be told apart. It is kept as it is (an old row is never sent
-- twice) and copied into claimed_at. The copy runs before the guard knows
-- the column, and per organisation because the table forces row security.

alter table approval_requests add column claimed_at timestamptz;

do $backfill$
declare
    org uuid;
    previous text := current_setting('kazsocial.tenant_id', true);
begin
    for org in select kazsocial_tenant_ids() loop
        perform set_config('kazsocial.tenant_id', org::text, true);
        update approval_requests set claimed_at = executed_at where executed_at is not null;
    end loop;
    perform set_config('kazsocial.tenant_id', coalesce(previous, ''), true);
end;
$backfill$;

-- The claim, read where a caller asks whether the approval was consumed.
create function kazsocial_approval_is_claimed(p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select coalesce(
        (select claimed_at is not null from approval_requests where id = p_request),
        false);
$$;

-- A claimed request is in flight for its exact text: a new draft version does
-- not supersede it, as an executed one is not superseded.
create or replace function kazsocial_bind_approval_request()
    returns trigger
    language plpgsql
    as $$
declare
    live integer;
begin
    if TG_OP = 'INSERT' and NEW.draft_id is not null then
        live := kazsocial_draft_version(NEW.tenant_id, NEW.draft_id);
        if NEW.draft_version is null then
            NEW.draft_version := live;
        elsif NEW.draft_version is distinct from live then
            raise exception 'the request does not match the draft';
        end if;
    end if;
    if TG_OP = 'UPDATE'
       and OLD.executed_at is null
       and OLD.claimed_at is null
       and OLD.status in ('pending', 'approved') then
        if OLD.draft_id is not null and (
            NEW.draft_id is distinct from OLD.draft_id
            or NEW.draft_version is distinct from OLD.draft_version) then
            NEW.status := 'superseded';
            NEW.draft_id := OLD.draft_id;
            NEW.draft_version := OLD.draft_version;
            NEW.subject_digest := OLD.subject_digest;
        elsif OLD.draft_id is null
              and OLD.subject_digest <> ''
              and NEW.subject_digest is distinct from OLD.subject_digest then
            NEW.status := 'superseded';
            NEW.subject_digest := OLD.subject_digest;
        end if;
    end if;
    return NEW;
end;
$$;

create or replace function kazsocial_supersede_on_draft()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.current_version is distinct from OLD.current_version then
        update approval_requests
            set status = 'superseded'
            where tenant_id = NEW.tenant_id
              and draft_id = NEW.id
              and status in ('pending', 'approved')
              and claimed_at is null
              and executed_at is null
              and draft_version is distinct from NEW.current_version;
    end if;
    return NEW;
end;
$$;

-- The guard, from 0005, with the claim beside the execution: each is recorded
-- once, never cleared, only on an approved request that still permits, and an
-- execution only after a claim. A new request carries neither.
create or replace function kazsocial_guard_approval_request()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP = 'INSERT' then
        if NEW.status = 'approved' then
            raise exception 'a request is approved only by its decisions';
        end if;
        if NEW.approvals_count <> 0 then
            raise exception 'approvals are counted from decisions';
        end if;
        if NEW.executed_at is not null then
            raise exception
                'an execution is recorded only for an approved request that still permits';
        end if;
        if NEW.claimed_at is not null then
            raise exception
                'a claim is recorded only for an approved request that still permits';
        end if;
        if NEW.required_approvals = 0 and not exists (
            select 1 from approval_policies p
            where p.tenant_id = NEW.tenant_id
              and p.id = NEW.policy_id
              and p.active
              and p.required_approvals = 0
        ) then
            raise exception
                'a policy auto-approval needs an active policy that requires no person';
        end if;
        if NEW.required_approvals = 0
           and not (
               (NEW.draft_id is not null
                and NEW.draft_version is not null
                and NEW.draft_version = kazsocial_draft_version(NEW.tenant_id, NEW.draft_id))
               or (NEW.draft_id is null and NEW.subject_digest <> '')
           ) then
            raise exception 'a policy auto-approval needs the live text';
        end if;
        if NEW.required_approvals = 0
           and kazsocial_tenant_setting_text(NEW.tenant_id, 'governor.public_approval') = 'required'
           and exists (
               select 1 from approval_policies p
               where p.tenant_id = NEW.tenant_id
                 and p.id = NEW.policy_id
                 and kazsocial_action_is_public(p.action)
           ) then
            raise exception 'a public action needs a person to approve it';
        end if;
        return NEW;
    end if;
    if NEW.required_approvals is distinct from OLD.required_approvals then
        raise exception 'the required approvals do not change';
    end if;
    if pg_trigger_depth() = 1
       and NEW.status = 'approved'
       and OLD.status is distinct from 'approved' then
        raise exception 'a request is approved only by its decisions';
    end if;
    if pg_trigger_depth() > 1
       and NEW.status = 'approved'
       and OLD.status is distinct from 'approved'
       and kazsocial_request_outcome(NEW.tenant_id, NEW.id) is distinct from 'approved' then
        raise exception 'a request is approved only by its decisions';
    end if;
    if pg_trigger_depth() = 1
       and NEW.approvals_count is distinct from OLD.approvals_count then
        raise exception 'approvals are counted from decisions';
    end if;
    if pg_trigger_depth() > 1
       and NEW.approvals_count is distinct from OLD.approvals_count
       and NEW.approvals_count is distinct from
           kazsocial_matching_approvals(NEW.tenant_id, NEW.id) then
        raise exception 'approvals are counted from decisions';
    end if;
    if NEW.claimed_at is distinct from OLD.claimed_at then
        if OLD.claimed_at is not null then
            raise exception 'a claim is recorded once';
        end if;
        if OLD.status is distinct from 'approved'
           or NEW.status is distinct from 'approved'
           or OLD.executed_at is not null
           or not kazsocial_request_permits(OLD.tenant_id, OLD.id) then
            raise exception
                'a claim is recorded only for an approved request that still permits';
        end if;
    end if;
    if NEW.executed_at is distinct from OLD.executed_at then
        if OLD.executed_at is not null then
            raise exception 'an execution is recorded once';
        end if;
        if OLD.status is distinct from 'approved'
           or NEW.status is distinct from 'approved'
           or not kazsocial_request_permits(OLD.tenant_id, OLD.id) then
            raise exception
                'an execution is recorded only for an approved request that still permits';
        end if;
        if OLD.claimed_at is null then
            raise exception 'an execution follows a claim';
        end if;
    end if;
    return NEW;
end;
$$;
