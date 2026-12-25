-- 0044_approval_chain: a policy's chain, and the record of who changed it.
--
-- Each step names one role or one member and how many minutes they have.
-- When that time passes, the next step is asked. The last step then expires,
-- is rejected, or keeps waiting, as the policy says. Time never approves.
-- A suspended organisation and quiet hours leave the request where it is.
-- One claim asks each step once. A closure tells the person who asked, once.

alter table approval_policies
    add column on_expiry text not null default 'expire'
        check (on_expiry in ('expire', 'reject', 'wait'));

alter table approval_requests
    add column step_index integer not null default 0 check (step_index >= 0);

create table approval_policy_steps (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    policy_id uuid not null,
    position integer not null check (position >= 0),
    approver_kind text not null check (approver_kind in ('role', 'member')),
    approver_id uuid not null,
    within_minutes integer not null check (within_minutes > 0),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, policy_id, position),
    foreign key (tenant_id, policy_id) references approval_policies (tenant_id, id) on delete cascade
);
create index approval_policy_steps_tenant_idx on approval_policy_steps (tenant_id, created_at);
create trigger approval_policy_steps_touch before update on approval_policy_steps
    for each row execute function kazsocial_touch_updated_at();
alter table approval_policy_steps enable row level security;
alter table approval_policy_steps force row level security;
create policy approval_policy_steps_tenant on approval_policy_steps
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Who changed a policy, and the new rule. Ids and minutes only: no message, no secret.
create table approval_policy_changes (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    policy_id uuid not null,
    changed_by uuid,
    changed_at timestamptz not null default now(),
    snapshot jsonb not null,
    unique (tenant_id, id),
    foreign key (tenant_id, policy_id) references approval_policies (tenant_id, id) on delete restrict,
    foreign key (tenant_id, changed_by) references members (tenant_id, id) on delete set null (changed_by)
);
create index approval_policy_changes_policy_idx
    on approval_policy_changes (tenant_id, policy_id, changed_at);
create index approval_policy_changes_tenant_idx on approval_policy_changes (tenant_id, changed_at);

create function kazsocial_approval_policy_changes_keep()
    returns trigger
    language plpgsql
    as $$
begin
    raise exception 'a policy change is kept';
end;
$$;

create trigger approval_policy_changes_keep
    before update or delete on approval_policy_changes
    for each row execute function kazsocial_approval_policy_changes_keep();
create trigger approval_policy_changes_no_truncate
    before truncate on approval_policy_changes
    for each statement execute function kazsocial_approval_policy_changes_keep();
alter table approval_policy_changes enable row level security;
alter table approval_policy_changes force row level security;
create policy approval_policy_changes_tenant on approval_policy_changes
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The step this request has asked, claimed once. asked_at is set after the ask left.
create table approval_step_claims (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    request_id uuid not null,
    step_index integer not null check (step_index >= 0),
    asked_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, request_id, step_index),
    foreign key (tenant_id, request_id) references approval_requests (tenant_id, id) on delete cascade
);
create index approval_step_claims_tenant_idx on approval_step_claims (tenant_id, created_at);
create trigger approval_step_claims_touch before update on approval_step_claims
    for each row execute function kazsocial_touch_updated_at();
alter table approval_step_claims enable row level security;
alter table approval_step_claims force row level security;
create policy approval_step_claims_tenant on approval_step_claims
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- One row when a rejected or expired request has been offered to its asker.
create table approval_closure_notices (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    request_id uuid not null,
    status text not null check (status in ('rejected', 'expired')),
    told_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, request_id, status),
    foreign key (tenant_id, request_id) references approval_requests (tenant_id, id) on delete cascade
);
create index approval_closure_notices_tenant_idx on approval_closure_notices (tenant_id, created_at);
create trigger approval_closure_notices_touch before update on approval_closure_notices
    for each row execute function kazsocial_touch_updated_at();
alter table approval_closure_notices enable row level security;
alter table approval_closure_notices force row level security;
create policy approval_closure_notices_tenant on approval_closure_notices
    using (tenant_id = current_setting('kazsocial.tenant_id')::uuid)
    with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- True when this member is the current step: the named member, or a holder of the named role.
create function kazsocial_member_on_step(p_tenant uuid, p_member uuid, p_request uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1
        from approval_requests r
        join approval_policy_steps s
          on s.tenant_id = r.tenant_id
         and s.policy_id = r.policy_id
         and s.position = r.step_index
        where r.tenant_id = p_tenant
          and r.id = p_request
          and (
              (s.approver_kind = 'member' and s.approver_id = p_member)
              or (
                  s.approver_kind = 'role'
                  and kazsocial_member_holds_role(
                      p_tenant, p_member, s.approver_id, r.workspace_id,
                      coalesce(r.account_id, kazsocial_draft_account(p_tenant, r.draft_id)),
                      kazsocial_workspace_org_unit(p_tenant, r.workspace_id))
              )
          )
    );
$$;

-- True when quiet hours cover this request now. A clock that cannot be read counts as quiet.
create function kazsocial_request_quiet(p_tenant uuid, p_request uuid)
    returns boolean
    language plpgsql
    stable
    as $$
declare
    rec record;
    q record;
    local_ts timestamp;
    day integer;
    tod time;
    started integer;
begin
    select workspace_id, account_id into rec
    from approval_requests
    where tenant_id = p_tenant and id = p_request;
    if not found then
        return false;
    end if;
    for q in
        select quiet_hours.timezone as zone, weekdays, starts_at_local, ends_at_local
        from quiet_hours
        where tenant_id = p_tenant
          and not archived
          and workspace_id = rec.workspace_id
          and (account_id is null or account_id is not distinct from rec.account_id)
    loop
        begin
            local_ts := timezone(q.zone, now());
        exception when others then
            return true;
        end;
        day := extract(isodow from local_ts)::integer - 1;
        tod := local_ts::time;
        if q.starts_at_local <= q.ends_at_local then
            if day = any (q.weekdays) and tod >= q.starts_at_local and tod < q.ends_at_local then
                return true;
            end if;
        else
            if tod >= q.starts_at_local and day = any (q.weekdays) then
                return true;
            end if;
            started := (day + 6) % 7;
            if tod < q.ends_at_local and started = any (q.weekdays) then
                return true;
            end if;
        end if;
    end loop;
    return false;
end;
$$;

-- The role list, and, when the policy has steps, only the current step.
create or replace function kazsocial_member_meets_required_roles(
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
          and not exists (
              select 1 from approval_policy_steps s
              where s.tenant_id = p.tenant_id and s.policy_id = p.id
          )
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
    )
    and (
        not exists (
            select 1
            from approval_requests r
            join approval_policy_steps s
              on s.tenant_id = r.tenant_id and s.policy_id = r.policy_id
            where r.tenant_id = p_tenant and r.id = p_request
        )
        or kazsocial_member_on_step(p_tenant, p_member, p_request)
        or (
            p_lender is not null
            and kazsocial_member_on_step(p_tenant, p_lender, p_request)
        )
    );
$$;

-- The guard of 0033, and the current step when the policy has one.
create or replace function kazsocial_approval_block(p_tenant uuid, p_member uuid, p_request uuid)
    returns text
    language plpgsql
    stable
    as $$
declare
    ws uuid;
    draft uuid;
    policy uuid;
    req_status text;
    req_expires timestamptz;
    requester uuid;
    account uuid;
    org_unit uuid;
    author uuid;
    second boolean := false;
    own_right boolean;
    lender uuid;
begin
    select workspace_id, draft_id, policy_id, status, expires_at, requested_by
        into ws, draft, policy, req_status, req_expires, requester
    from approval_requests
    where tenant_id = p_tenant and id = p_request;
    if not found then
        return 'the request is closed';
    end if;
    if not kazsocial_member_active(p_tenant, p_member) then
        return 'the member is not active';
    end if;
    if requester = p_member then
        return 'the member may not approve their own request';
    end if;
    if policy is not null then
        select p.account_id, p.second_approver into account, second
        from approval_policies p
        where p.tenant_id = p_tenant and p.id = policy;
    end if;
    if draft is not null then
        author := kazsocial_draft_author(p_tenant, draft);
        account := kazsocial_draft_account(p_tenant, draft);
    end if;
    if coalesce(second, false)
        and (author = p_member or kazsocial_draft_wrote(p_tenant, draft, p_member))
    then
        return 'the member may not approve their own request';
    end if;
    org_unit := kazsocial_workspace_org_unit(p_tenant, ws);
    own_right := kazsocial_member_may(p_tenant, p_member, 'approval.decide', ws, account, org_unit)
        or kazsocial_member_may(
            p_tenant, p_member, 'approval.edit_and_approve', ws, account, org_unit);
    lender := kazsocial_approval_lender(
        p_tenant, p_member, ws, account, org_unit, requester, author, coalesce(second, false));
    if not own_right and coalesce(second, false)
        and kazsocial_draft_wrote(p_tenant, draft, lender)
    then
        return 'the member may not approve their own request';
    end if;
    if not own_right and lender is null then
        if exists (
            select 1
            from delegations d
            where d.tenant_id = p_tenant
              and d.to_member_id = p_member
              and d.role_id is not null
              and d.revoked_at is null
              and d.starts_at <= now()
              and now() < d.ends_at
              and (d.workspace_id is null or d.workspace_id = ws)
              and kazsocial_member_holds_role(
                  d.tenant_id, d.from_member_id, d.role_id, ws, account, org_unit)
              and (kazsocial_role_may(d.tenant_id, d.role_id, 'approval.decide')
                   or kazsocial_role_may(d.tenant_id, d.role_id, 'approval.edit_and_approve'))
              and (d.from_member_id = requester
                   or (coalesce(second, false) and d.from_member_id = author))
        ) then
            return 'the member may not approve their own request';
        end if;
        return 'the member may not approve';
    end if;
    if req_status <> 'pending' then
        return 'the request is closed';
    end if;
    if req_expires is not null and req_expires <= now() then
        return 'the request has expired';
    end if;
    if policy is not null
       and exists (
           select 1 from approval_policy_steps s
           where s.tenant_id = p_tenant and s.policy_id = policy
       )
       and not kazsocial_member_on_step(p_tenant, p_member, p_request)
       and not (
           lender is not null
           and kazsocial_member_on_step(p_tenant, lender, p_request)
       )
    then
        return 'the member may not approve';
    end if;
    return null;
end;
$$;

-- Pending, and this member's step has moved on: the earlier card says so.
create or replace function kazsocial_request_closing(
    p_tenant uuid, p_request uuid, p_member uuid)
    returns text
    language sql
    stable
    as $$
    select case
        when r.status <> 'pending' then r.status
        when exists (
            select 1 from approval_policy_steps s
            where s.tenant_id = r.tenant_id and s.policy_id = r.policy_id
        ) and not kazsocial_member_on_step(r.tenant_id, p_member, r.id) then 'passed_on'
        when exists (
            select 1 from approval_decisions d
            where d.tenant_id = p_tenant and d.request_id = p_request
              and d.decided_by = p_member and d.channel = 'web'
        ) then r.status
    end
    from approval_requests r
    where r.tenant_id = p_tenant and r.id = p_request
$$;

-- A policy with steps is moved by the chain, not closed here.
create or replace function kazsocial_expire_due_approvals(p_tenant uuid)
    returns integer
    language plpgsql
    as $$
declare
    closed integer;
begin
    update approval_requests
        set status = 'expired'
        where tenant_id = p_tenant
          and status = 'pending'
          and executed_at is null
          and expires_at is not null
          and expires_at <= now()
          and not exists (
              select 1 from approval_policy_steps s
              where s.tenant_id = approval_requests.tenant_id
                and s.policy_id = approval_requests.policy_id
          );
    get diagnostics closed = row_count;
    return closed;
end;
$$;

-- Move due steps, or close the last one. Returns who to ask, once per claim.
create function kazsocial_advance_approval_chain(p_tenant uuid)
    returns table (
        request_id uuid,
        step_index integer,
        kind text,
        member_id uuid,
        locale text,
        reason_en text,
        reason_ar text
    )
    language plpgsql
    as $$
#variable_conflict use_column
declare
    rec record;
    nxt record;
    ending text;
begin
    if not kazsocial_tenant_active(p_tenant) then
        return;
    end if;
    for rec in
        select r.id, r.policy_id, r.step_index
        from approval_requests r
        where r.tenant_id = p_tenant
          and r.status = 'pending'
          and r.executed_at is null
          and r.expires_at is not null
          and r.expires_at <= now()
          and exists (
              select 1 from approval_policy_steps s
              where s.tenant_id = r.tenant_id and s.policy_id = r.policy_id
          )
        order by r.id
        for update of r skip locked
    loop
        if kazsocial_request_quiet(p_tenant, rec.id) then
            continue;
        end if;
        select s.position, s.within_minutes into nxt
        from approval_policy_steps s
        where s.tenant_id = p_tenant
          and s.policy_id = rec.policy_id
          and s.position = rec.step_index + 1;
        if found then
            insert into approval_step_claims (id, tenant_id, request_id, step_index)
            values (gen_random_uuid(), p_tenant, rec.id, nxt.position)
            on conflict (tenant_id, request_id, step_index) do nothing;
            update approval_requests
                set step_index = nxt.position,
                    expires_at = now() + make_interval(mins => nxt.within_minutes)
                where tenant_id = p_tenant
                  and id = rec.id
                  and status = 'pending'
                  and step_index = rec.step_index;
        else
            select p.on_expiry into ending
            from approval_policies p
            where p.tenant_id = p_tenant and p.id = rec.policy_id;
            if ending = 'wait' then
                update approval_requests
                    set expires_at = null
                    where tenant_id = p_tenant and id = rec.id and status = 'pending';
            elsif ending = 'reject' then
                update approval_requests
                    set status = 'rejected', decided_at = coalesce(decided_at, now())
                    where tenant_id = p_tenant and id = rec.id and status = 'pending';
            else
                update approval_requests
                    set status = 'expired', decided_at = coalesce(decided_at, now())
                    where tenant_id = p_tenant and id = rec.id and status = 'pending';
            end if;
        end if;
    end loop;
    return query
        select c.request_id, c.step_index, 'ask'::text, m.id,
               kazsocial_member_locale(p_tenant, m.id),
               'A request is waiting for you.'::text,
               'طلب ينتظرك.'::text
        from approval_step_claims c
        join approval_requests r
          on r.tenant_id = c.tenant_id and r.id = c.request_id
        join kazsocial_member_ids(p_tenant) m on true
        where c.tenant_id = p_tenant
          and c.asked_at is null
          and r.status = 'pending'
          and r.step_index = c.step_index
          and kazsocial_member_on_step(p_tenant, m.id, c.request_id)
        order by c.request_id, m.id
        for update of c skip locked;
end;
$$;

-- Rejected and expired requests, including one to delete a post, told once.
create function kazsocial_claim_approval_closures(p_tenant uuid)
    returns table (
        request_id uuid,
        step_index integer,
        kind text,
        member_id uuid,
        locale text,
        reason_en text,
        reason_ar text
    )
    language plpgsql
    as $$
#variable_conflict use_column
begin
    if not kazsocial_tenant_active(p_tenant) then
        return;
    end if;
    insert into approval_closure_notices (id, tenant_id, request_id, status)
    select gen_random_uuid(), r.tenant_id, r.id, r.status
    from approval_requests r
    where r.tenant_id = p_tenant
      and r.status in ('rejected', 'expired')
      and r.requested_by is not null
    on conflict (tenant_id, request_id, status) do nothing;
    return query
        select n.request_id, 0, n.status, r.requested_by,
               kazsocial_member_locale(p_tenant, r.requested_by),
               coalesce(
                   (select d.comment from approval_decisions d
                    where d.tenant_id = r.tenant_id and d.request_id = r.id
                      and d.decision = 'reject'
                      and d.comment is not null and d.comment <> ''
                    order by d.decided_at desc limit 1),
                   case when n.status = 'expired'
                        then 'The time to decide ended.'
                        else 'The request was rejected.' end),
               coalesce(
                   (select d.comment from approval_decisions d
                    where d.tenant_id = r.tenant_id and d.request_id = r.id
                      and d.decision = 'reject'
                      and d.comment is not null and d.comment <> ''
                    order by d.decided_at desc limit 1),
                   case when n.status = 'expired'
                        then 'انتهى وقت البت.'
                        else 'رُفض الطلب.' end)
        from approval_closure_notices n
        join approval_requests r
          on r.tenant_id = n.tenant_id and r.id = n.request_id
        where n.tenant_id = p_tenant
          and n.told_at is null
          and not kazsocial_request_quiet(p_tenant, n.request_id)
        order by n.request_id
        for update of n skip locked;
end;
$$;

create function kazsocial_mark_approval_told(
    p_tenant uuid, p_request uuid, p_kind text)
    returns void
    language plpgsql
    as $$
begin
    if p_kind = 'ask' then
        update approval_step_claims
            set asked_at = now()
            where tenant_id = p_tenant and request_id = p_request and asked_at is null;
    elsif p_kind in ('rejected', 'expired') then
        update approval_closure_notices
            set told_at = now()
            where tenant_id = p_tenant and request_id = p_request
              and status = p_kind and told_at is null;
    end if;
end;
$$;
