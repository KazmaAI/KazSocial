-- 0004_approval_tally: a request is approved only by its decisions.
--
-- Nobody sets status 'approved' or approvals_count by hand. A direct update fails.
-- The tally runs after a decision is inserted, and after a request is inserted
-- (the policy auto-approval). It runs inside that trigger, so the guard can tell
-- it from a direct statement: pg_trigger_depth() is 1 for a direct statement
-- and greater than 1 for the tally's update.
--
-- Approve and edit_and_approve count. The members are distinct (the table
-- already allows one decision per member). The decision must match the
-- request's draft version or its digest. When the policy names required
-- roles, the member holds each of them, or the lender recorded on the
-- decision does. second_approver is the rule already in kazsocial_approval_block:
-- the draft's author cannot decide, and neither can a lender who is the author.
-- The count applies that exclusion again.
--
-- A reject closes the request as rejected. request_changes closes it as
-- changes_requested. A reject wins when both are present. Abstain does neither.
--
-- required_approvals = 0 is a policy auto-approval. It is recorded on the
-- request itself: status approved, approvals_count 0, decided_at set, and the
-- policy id. There is no decision row, because there is no member. The policy
-- must be active and its own required_approvals must be 0. Anything else is
-- refused at insert. This does not waive a floor. The request still permits
-- only while its text is the live text, executed_at is not set by the
-- auto-approval, and Governor.permit is still the only issuer of a permit.
--
-- executed_at is set once, only for an approved request that still permits,
-- and it is never cleared.

-- True when the request still names the live draft version, or a non-empty digest.
create function kazsocial_request_text_live(p_tenant uuid, p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from approval_requests r
        where r.tenant_id = p_tenant
          and r.id = p_request
          and (
              (r.draft_id is not null
               and r.draft_version is not null
               and r.draft_version = kazsocial_draft_version(r.tenant_id, r.draft_id))
              or (r.draft_id is null and r.subject_digest <> '')
          )
    );
$$;

-- True when this decision was about the version or the digest the request stores.
create function kazsocial_decision_matches(p_tenant uuid, p_request uuid, p_decision uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from approval_decisions d
        join approval_requests r
          on r.tenant_id = d.tenant_id and r.id = d.request_id
        where d.tenant_id = p_tenant
          and d.id = p_decision
          and r.id = p_request
          and (
              (r.draft_id is not null
               and d.draft_version is not distinct from r.draft_version)
              or (r.draft_id is null
                  and r.subject_digest <> ''
                  and d.subject_digest = r.subject_digest)
          )
    );
$$;

-- True when every required role is held by the member or by the lender.
-- An empty list, or a request with no policy, is true. Always true or false.
create function kazsocial_member_meets_required_roles(
    p_tenant uuid, p_member uuid, p_lender uuid, p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select not exists (
        select 1
        from approval_requests r
        join approval_policies p
          on p.tenant_id = r.tenant_id and p.id = r.policy_id
        cross join unnest(p.required_role_ids) as required_role(role_id)
        where r.tenant_id = p_tenant
          and r.id = p_request
          and not (
              kazsocial_member_holds_role(
                  p_tenant, p_member, required_role.role_id, r.workspace_id,
                  case when r.draft_id is not null
                       then kazsocial_draft_account(p_tenant, r.draft_id)
                       else p.account_id end,
                  kazsocial_workspace_org_unit(p_tenant, r.workspace_id))
              or (
                  p_lender is not null
                  and kazsocial_member_holds_role(
                      p_tenant, p_lender, required_role.role_id, r.workspace_id,
                      case when r.draft_id is not null
                           then kazsocial_draft_account(p_tenant, r.draft_id)
                           else p.account_id end,
                      kazsocial_workspace_org_unit(p_tenant, r.workspace_id))
              )
          )
    );
$$;

-- Distinct members whose approve or edit_and_approve matches the request,
-- meets the required roles, and is not the author when second_approver is set.
create function kazsocial_matching_approvals(p_tenant uuid, p_request uuid)
    returns integer
    language sql
    stable
    as $$
    select count(distinct d.decided_by)::integer
    from approval_decisions d
    join approval_requests r
      on r.tenant_id = d.tenant_id and r.id = d.request_id
    left join approval_policies p
      on p.tenant_id = r.tenant_id and p.id = r.policy_id
    where d.tenant_id = p_tenant
      and d.request_id = p_request
      and d.decision in ('approve', 'edit_and_approve')
      and kazsocial_decision_matches(p_tenant, p_request, d.id)
      and kazsocial_member_meets_required_roles(
          p_tenant, d.decided_by, d.delegated_from, p_request)
      and (
          not coalesce(p.second_approver, false)
          or r.draft_id is null
          or kazsocial_draft_author(r.tenant_id, r.draft_id) is null
          or (
              d.decided_by is distinct from kazsocial_draft_author(r.tenant_id, r.draft_id)
              and (d.delegated_from is null
                   or d.delegated_from is distinct from
                      kazsocial_draft_author(r.tenant_id, r.draft_id))
          )
      );
$$;

-- The status the decisions justify. pending when they do not close or approve.
-- A policy auto-approval (required_approvals 0, active policy that also
-- requires none) is approved only while the text is live.
create function kazsocial_request_outcome(p_tenant uuid, p_request uuid)
    returns text
    language plpgsql
    stable
    as $$
declare
    req approval_requests%rowtype;
    approvals integer;
begin
    select * into req
    from approval_requests
    where tenant_id = p_tenant and id = p_request;
    if not found then
        return 'pending';
    end if;
    if exists (
        select 1 from approval_decisions d
        where d.tenant_id = p_tenant
          and d.request_id = p_request
          and d.decision = 'reject'
          and kazsocial_decision_matches(p_tenant, p_request, d.id)
    ) then
        return 'rejected';
    end if;
    if exists (
        select 1 from approval_decisions d
        where d.tenant_id = p_tenant
          and d.request_id = p_request
          and d.decision = 'request_changes'
          and kazsocial_decision_matches(p_tenant, p_request, d.id)
    ) then
        return 'changes_requested';
    end if;
    if not kazsocial_request_text_live(p_tenant, p_request) then
        return 'pending';
    end if;
    if req.required_approvals = 0 then
        if exists (
            select 1 from approval_policies p
            where p.tenant_id = p_tenant
              and p.id = req.policy_id
              and p.active
              and p.required_approvals = 0
        ) then
            return 'approved';
        end if;
        return 'pending';
    end if;
    approvals := kazsocial_matching_approvals(p_tenant, p_request);
    if approvals >= req.required_approvals then
        return 'approved';
    end if;
    return 'pending';
end;
$$;

-- Write the outcome onto a pending request. Does nothing once the request
-- has left pending, or once it has been executed.
create function kazsocial_approval_tally(p_tenant uuid, p_request uuid)
    returns void
    language plpgsql
    as $$
declare
    req approval_requests%rowtype;
    outcome text;
    approvals integer;
begin
    select * into req
    from approval_requests
    where tenant_id = p_tenant and id = p_request;
    if not found or req.status <> 'pending' or req.executed_at is not null then
        return;
    end if;
    outcome := kazsocial_request_outcome(p_tenant, p_request);
    approvals := kazsocial_matching_approvals(p_tenant, p_request);
    if outcome = 'pending' and approvals = req.approvals_count then
        return;
    end if;
    update approval_requests
        set status = outcome,
            approvals_count = approvals,
            decided_at = case
                when outcome = 'pending' then decided_at
                else coalesce(decided_at, now())
            end
        where tenant_id = p_tenant and id = p_request;
end;
$$;

create function kazsocial_tally_approval_decision()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_approval_tally(NEW.tenant_id, NEW.request_id);
    return NEW;
end;
$$;

create trigger approval_decisions_tally
    after insert on approval_decisions
    for each row execute function kazsocial_tally_approval_decision();

create function kazsocial_tally_approval_request()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_approval_tally(NEW.tenant_id, NEW.id);
    return NEW;
end;
$$;

create trigger approval_requests_tally
    after insert on approval_requests
    for each row execute function kazsocial_tally_approval_request();

-- Refuse a hand-set approval or a hand-set count. The tally's own update
-- is nested under the insert trigger, so its depth is greater than 1, and
-- it still has to match the outcome the decisions justify.
create function kazsocial_guard_approval_request()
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
    end if;
    return NEW;
end;
$$;

create trigger approval_requests_guard
    before insert or update on approval_requests
    for each row execute function kazsocial_guard_approval_request();

-- An approve that does not meet the policy's required roles is refused.
-- Reject and request_changes use the permission check only.
create function kazsocial_guard_required_roles()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.decision in ('approve', 'edit_and_approve')
       and not kazsocial_member_meets_required_roles(
           NEW.tenant_id, NEW.decided_by, NEW.delegated_from, NEW.request_id) then
        raise exception 'the member does not hold a required role';
    end if;
    return NEW;
end;
$$;

create trigger approval_decisions_roles
    before insert on approval_decisions
    for each row execute function kazsocial_guard_required_roles();

-- The status is not enough. The outcome the decisions justify must be
-- approved, the text must still be live, and the request must not have
-- been executed. Always true or false.
create or replace function kazsocial_request_permits(p_tenant uuid, p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from approval_requests r
        where r.tenant_id = p_tenant
          and r.id = p_request
          and r.status = 'approved'
          and r.executed_at is null
          and kazsocial_request_text_live(p_tenant, p_request)
          and kazsocial_request_outcome(p_tenant, p_request) = 'approved'
    );
$$;
