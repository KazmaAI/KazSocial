-- 0001_flows: Flows and their runs. A flow is data. A run stores ids, never message text.
-- Retention is the privacy data class 'flows'. The tables are on the forget path.
-- One interaction is answered at most once, across every flow, and only by a reply
-- (flows.answer or flows.send_private). An unknown outcome holds that slot and is never retried.
-- Deleting the flow keeps the run that holds the slot.
--
-- Limits that name a row: person, circuit, workspace, approval policy.
-- Deleting that row archives the flow and sets stopped. The scope stays 'one'
-- and the foreign key nulls the id, so the flow cannot become active until
-- the scope and the id agree again. Approval stays 'policy' when its policy goes.
-- created_by names who created the flow. Deleting the member nulls it and
-- leaves the flow as it was. network_id, interaction_kind, group_ref, subject
-- and language are text. Nothing deletes them, so a delete cannot widen them.

-- Stop a flow when the row it is limited to goes away. The foreign key then nulls the id.
create function kazsocial_stop_flow_for_person() returns trigger
language plpgsql as $$
begin
    update flows
        set status = 'archived', stopped = 'person_deleted'
        where tenant_id = old.tenant_id and person_id = old.id;
    return old;
end;
$$;

create function kazsocial_stop_flow_for_circuit() returns trigger
language plpgsql as $$
begin
    update flows
        set status = 'archived', stopped = 'circuit_deleted'
        where tenant_id = old.tenant_id and circuit_id = old.id;
    return old;
end;
$$;

create function kazsocial_stop_flow_for_policy() returns trigger
language plpgsql as $$
begin
    update flows
        set status = 'archived', stopped = 'policy_deleted'
        where tenant_id = old.tenant_id and approval_policy_id = old.id;
    return old;
end;
$$;

create function kazsocial_stop_flow_for_workspace() returns trigger
language plpgsql as $$
begin
    update flows
        set status = 'archived', stopped = 'workspace_deleted'
        where tenant_id = old.tenant_id and workspace_id = old.id;
    return old;
end;
$$;

create trigger conv_people_stop_flows before delete on conv_people
    for each row execute function kazsocial_stop_flow_for_person();
create trigger governor_circuits_stop_flows before delete on governor_circuits
    for each row execute function kazsocial_stop_flow_for_circuit();
create trigger approval_policies_stop_flows before delete on approval_policies
    for each row execute function kazsocial_stop_flow_for_policy();
create trigger workspaces_stop_flows before delete on workspaces
    for each row execute function kazsocial_stop_flow_for_workspace();

-- One flow: trigger, conditions, action, approval. network_id empty means any network.
-- active_from and active_until empty means any time of day. active_timezone is the
-- IANA name those times are read in.
create table flows (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    workspace_scope text not null default 'any' check (workspace_scope in ('any', 'one')),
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
    active_timezone text not null default 'UTC',
    approval_policy_id uuid,
    stopped text not null default '',
    created_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    check (status <> 'active' or approval <> 'policy' or approval_policy_id is not null),
    check (status <> 'active' or stopped = ''),
    check (status <> 'active' or (person_scope = 'any') = (person_id is null)),
    check (status <> 'active' or (circuit_scope = 'any') = (circuit_id is null)),
    check (status <> 'active' or (workspace_scope = 'any') = (workspace_id is null)),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, circuit_id) references governor_circuits (tenant_id, id) on delete set null (circuit_id),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, approval_policy_id) references approval_policies (tenant_id, id) on delete set null (approval_policy_id),
    foreign key (tenant_id, created_by) references members (tenant_id, id) on delete set null (created_by)
);
create index flows_tenant_idx on flows (tenant_id, created_at);
create index flows_status_idx on flows (tenant_id, status);
create trigger flows_touch before update on flows
    for each row execute function kazsocial_touch_updated_at();
alter table flows enable row level security;
alter table flows force row level security;
create policy flows_tenant on flows using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- One pass of one flow. No message text. action_id is the action this run took,
-- kept after the flow itself changes or is deleted.
-- Deleting the interaction removes the run. The slot that survives that is flow_answers.
-- The run, the interaction it names and the slot it holds are one account.
create table flow_runs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    flow_id uuid,
    action_id text not null,
    status text not null check (status in ('queued', 'running', 'waiting_for_approval', 'done', 'refused', 'failed', 'unknown')),
    ask_kind text not null check (ask_kind in ('question', 'task', 'unknown')),
    interaction_id uuid,
    answer_id uuid,
    account_id uuid,
    person_id uuid,
    draft_id uuid,
    decision_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    check (action_id not in ('flows.answer', 'flows.send_private')
        or interaction_id is not null),
    check (action_id not in ('flows.answer', 'flows.send_private')
        or status in ('refused', 'failed')
        or answer_id is not null),
    check (interaction_id is null or account_id is not null),
    check (answer_id is null or account_id is not null),
    foreign key (tenant_id, flow_id) references flows (tenant_id, id) on delete set null (flow_id),
    foreign key (tenant_id, interaction_id) references conv_interactions (tenant_id, id) on delete cascade,
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id),
    foreign key (tenant_id, person_id) references conv_people (tenant_id, id) on delete set null (person_id),
    foreign key (tenant_id, draft_id) references conv_drafts (tenant_id, id) on delete set null (draft_id),
    foreign key (tenant_id, decision_id) references governor_decisions (tenant_id, id) on delete set null (decision_id)
);
create index flow_runs_tenant_idx on flow_runs (tenant_id, created_at);
create index flow_runs_flow_idx on flow_runs (tenant_id, flow_id);
create unique index flow_runs_answer_idx on flow_runs (answer_id)
    where answer_id is not null;
create unique index flow_runs_one_answer_idx on flow_runs (tenant_id, interaction_id)
    where interaction_id is not null
      and action_id in ('flows.answer', 'flows.send_private')
      and status in ('queued', 'running', 'waiting_for_approval', 'done', 'unknown');
create trigger flow_runs_touch before update on flow_runs
    for each row execute function kazsocial_touch_updated_at();
alter table flow_runs enable row level security;
alter table flow_runs force row level security;
create policy flow_runs_tenant on flow_runs using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The answer slot that outlives retention of the interaction.
-- post_key is a keyed digest of the network post id. No message text, no raw post id.
-- Deleting conv_interactions does not delete this row. Deleting the account does.
-- A forget, or a deletion of the content on the network, deletes it by post_key.
-- That also deletes the reply run, so the two can go in either order.
-- release_answer nulls the link only when every run on the slot is refused or failed,
-- and then deletes the slot. It never deletes the run, and it never touches a
-- run that is done or unknown.
create table flow_answers (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    post_key text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    unique (tenant_id, account_id, post_key),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade
);
create index flow_answers_tenant_idx on flow_answers (tenant_id, created_at);
create trigger flow_answers_touch before update on flow_answers
    for each row execute function kazsocial_touch_updated_at();
alter table flow_answers enable row level security;
alter table flow_answers force row level security;
create policy flow_answers_tenant on flow_answers using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
alter table flow_runs
    add foreign key (tenant_id, answer_id) references flow_answers (tenant_id, id) on delete cascade;

-- The run, the interaction it names and the slot it holds are one account.
-- The interaction's account comes from conversations. This module does not read that table.
create function kazsocial_flow_run_same_account() returns trigger
    language plpgsql as $$
declare
    other uuid;
begin
    if new.interaction_id is not null then
        if kazsocial_interaction_account(new.tenant_id, new.interaction_id)
           is distinct from new.account_id then
            raise exception 'the run and its interaction name different accounts'
                using errcode = 'check_violation';
        end if;
    end if;
    if new.answer_id is not null then
        select account_id into other from flow_answers
            where tenant_id = new.tenant_id and id = new.answer_id;
        if other is distinct from new.account_id then
            raise exception 'the run and its slot name different accounts'
                using errcode = 'check_violation';
        end if;
    end if;
    return new;
end;
$$;
create trigger flow_runs_same_account before insert or update on flow_runs
    for each row execute function kazsocial_flow_run_same_account();

-- An interaction or a slot cannot change account while a run still names it.
create function kazsocial_freeze_interaction_account() returns trigger
    language plpgsql as $$
begin
    if new.account_id is distinct from old.account_id then
        if exists (
            select 1 from flow_runs
                where tenant_id = old.tenant_id and interaction_id = old.id
        ) then
            raise exception 'an interaction with a run changed account'
                using errcode = 'check_violation';
        end if;
    end if;
    return new;
end;
$$;
create trigger conv_interactions_freeze_account before update on conv_interactions
    for each row execute function kazsocial_freeze_interaction_account();

create function kazsocial_freeze_answer_account() returns trigger
    language plpgsql as $$
begin
    if new.account_id is distinct from old.account_id then
        if exists (
            select 1 from flow_runs
                where tenant_id = old.tenant_id and answer_id = old.id
        ) then
            raise exception 'a slot with a run changed account'
                using errcode = 'check_violation';
        end if;
    end if;
    return new;
end;
$$;
create trigger flow_answers_freeze_account before update on flow_answers
    for each row execute function kazsocial_freeze_answer_account();

-- Drop the slot of a refused or failed reply. A done or unknown run keeps its slot.
create function kazsocial_release_flow_answer(p_tenant uuid, p_account uuid, p_post_key text)
    returns void
    language plpgsql as $$
declare
    ans uuid;
begin
    select id into ans from flow_answers
        where tenant_id = p_tenant and account_id = p_account and post_key = p_post_key;
    if ans is null then
        return;
    end if;
    if exists (
        select 1 from flow_runs
            where answer_id = ans and status not in ('refused', 'failed')
    ) then
        raise exception 'a finished reply still holds this slot' using errcode = 'check_violation';
    end if;
    update flow_runs set answer_id = null where answer_id = ans;
    delete from flow_answers where id = ans;
end;
$$;

-- Delete the slot by the digest on the deletion row, and the run of that
-- interaction. The raw external id is not the digest.
create function kazsocial_flows_on_network_deletion()
    returns trigger
    language plpgsql
    as $$
begin
    if TG_OP = 'UPDATE' and (NEW.lifted_at is not null or OLD.lifted_at is null) then
        return NEW;
    end if;
    if NEW.subject = 'content' and NEW.post_key <> '' then
        delete from flow_answers
            where tenant_id = NEW.tenant_id
              and account_id = NEW.account_id
              and post_key = NEW.post_key;
    end if;
    if NEW.subject = 'person' then
        delete from flow_runs
            where tenant_id = NEW.tenant_id
              and interaction_id in (
                  select kazsocial_person_interaction_ids(
                      NEW.tenant_id, NEW.account_id, NEW.external_id)
              );
    else
        delete from flow_runs
            where tenant_id = NEW.tenant_id
              and interaction_id in (
                  select kazsocial_interaction_ids(
                      NEW.tenant_id, NEW.account_id, NEW.external_id)
              );
    end if;
    return NEW;
end;
$$;

create trigger conv_network_deletions_flows
    after insert or update of kind, lifted_at on conv_network_deletions
    for each row execute function kazsocial_flows_on_network_deletion();
