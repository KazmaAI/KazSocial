-- 0001_flows: Flows and their runs. A flow is data. A run stores ids, never message text.
-- Retention is the privacy data class 'flows'. Both tables are on the forget path.
-- One interaction is answered at most once, across every flow, and only by a reply
-- (flows.answer or flows.send_private). An unknown outcome holds that slot and is never retried.
-- Deleting the person, circuit or approval policy stops the flow. It does not clear the limit
-- and leave the flow open. Deleting the flow keeps the run that holds the slot.

-- Stop a flow when the row it is limited to goes away. The foreign key then nulls the id.
-- person_scope or circuit_scope stays 'one', and stopped is set, so the flow cannot become
-- active for anyone.
create function kazmax_stop_flow_for_person() returns trigger
language plpgsql as $$
begin
    update flows
        set status = 'archived', stopped = 'person_deleted'
        where tenant_id = old.tenant_id and person_id = old.id;
    return old;
end;
$$;

create function kazmax_stop_flow_for_circuit() returns trigger
language plpgsql as $$
begin
    update flows
        set status = 'archived', stopped = 'circuit_deleted'
        where tenant_id = old.tenant_id and circuit_id = old.id;
    return old;
end;
$$;

create function kazmax_stop_flow_for_policy() returns trigger
language plpgsql as $$
begin
    update flows
        set status = 'archived', stopped = 'policy_deleted',
            approval = 'automatic', approval_policy_id = null
        where tenant_id = old.tenant_id and approval_policy_id = old.id;
    return old;
end;
$$;

create trigger conv_people_stop_flows before delete on conv_people
    for each row execute function kazmax_stop_flow_for_person();
create trigger governor_circuits_stop_flows before delete on governor_circuits
    for each row execute function kazmax_stop_flow_for_circuit();
create trigger approval_policies_stop_flows before delete on approval_policies
    for each row execute function kazmax_stop_flow_for_policy();

-- One flow: trigger, conditions, action, approval. network_id empty means any network.
-- active_from and active_until empty means any time of day.
create table flows (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    name text not null,
    status text not null default 'active' check (status in ('active', 'paused', 'archived')),
    trigger_id text not null,
    action_id text not null,
    approval text not null check (approval in ('automatic', 'policy')),
    network_id text not null default '',
    interaction_kind text not null default '',
    circuit_scope text not null default 'any' check (circuit_scope in ('any', 'one')),
    circuit_id uuid,
    person_scope text not null default 'any' check (person_scope in ('any', 'one')),
    person_id uuid,
    group_ref text not null default '',
    subject text not null default '',
    language text not null default '',
    active_from time,
    active_until time,
    approval_policy_id uuid,
    stopped text not null default '',
    created_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    check (approval <> 'policy' or approval_policy_id is not null),
    check (status <> 'active' or stopped = ''),
    check (status <> 'active' or person_scope = 'any' or person_id is not null),
    check (status <> 'active' or circuit_scope = 'any' or circuit_id is not null),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, circuit_id) references governor_circuits (tenant_id, id) on delete set null (circuit_id),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, approval_policy_id) references approval_policies (tenant_id, id) on delete set null (approval_policy_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index flows_tenant_idx on flows (tenant_id, created_at);
create index flows_status_idx on flows (tenant_id, status);
create trigger flows_touch before update on flows
    for each row execute function kazmax_touch_updated_at();
alter table flows enable row level security;
alter table flows force row level security;
create policy flows_tenant on flows using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- One pass of one flow. No message text. action_id is the action this run took,
-- kept after the flow itself changes or is deleted.
create table flow_runs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    flow_id uuid,
    action_id text not null,
    status text not null check (status in ('queued', 'running', 'waiting_for_approval', 'done', 'refused', 'failed', 'unknown')),
    ask_kind text not null check (ask_kind in ('question', 'task', 'unknown')),
    interaction_id uuid,
    account_id uuid,
    person_id uuid,
    draft_id uuid,
    decision_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, flow_id) references flows (tenant_id, id) on delete set null (flow_id),
    foreign key (tenant_id, interaction_id) references conv_interactions (tenant_id, id) on delete cascade,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, draft_id) references conv_drafts (tenant_id, id) on delete set null (draft_id),
    foreign key (tenant_id, decision_id) references governor_decisions (tenant_id, id) on delete set null (decision_id)
);
create index flow_runs_tenant_idx on flow_runs (tenant_id, created_at);
create index flow_runs_flow_idx on flow_runs (tenant_id, flow_id);
create unique index flow_runs_one_answer_idx on flow_runs (tenant_id, interaction_id)
    where interaction_id is not null
      and action_id in ('flows.answer', 'flows.send_private')
      and status in ('queued', 'running', 'waiting_for_approval', 'done', 'unknown');
create trigger flow_runs_touch before update on flow_runs
    for each row execute function kazmax_touch_updated_at();
alter table flow_runs enable row level security;
alter table flow_runs force row level security;
create policy flow_runs_tenant on flow_runs using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
