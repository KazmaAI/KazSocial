-- 0024_stop_switch_action: a stop switch of one kind of action says which.
--
-- The action is the action's own id, or channel.card for approval cards. A row
-- that names none (only one written outside the adapter) covers every action:
-- an operator stopped something and the row does not say what.

alter table kill_switches add column action text not null default '';

-- A named action gives the row its scope id, so the one switch per scope and
-- scope id that 0001 keeps is one switch per action.
create function kazsocial_guard_kill_switch()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.action = '' then
        return NEW;
    end if;
    if NEW.scope <> 'action_type' then
        raise exception 'kazsocial stop switch: only an action switch names an action';
    end if;
    if NEW.action <> 'channel.card'
       and kazsocial_action_visibility(NEW.action) not in ('public', 'private') then
        raise exception 'kazsocial stop switch: the action is not known';
    end if;
    NEW.scope_id := md5(NEW.action)::uuid;
    return NEW;
end;
$$;

create trigger kill_switches_action
    before insert or update of scope, scope_id, action on kill_switches
    for each row execute function kazsocial_guard_kill_switch();

-- A workspace or account switch names a row that is there. Rows stored before
-- this are kept as they are, and can still be released.
alter table kill_switches
    add column covered_workspace uuid
        generated always as (case when scope = 'workspace' then scope_id end) stored,
    add column covered_account uuid
        generated always as (case when scope = 'account' then scope_id end) stored;
alter table kill_switches
    add constraint kill_switches_workspace_there
        foreign key (tenant_id, covered_workspace)
        references workspaces (tenant_id, id) on delete cascade not valid,
    add constraint kill_switches_account_there
        foreign key (tenant_id, covered_account)
        references conv_accounts (tenant_id, id) on delete cascade not valid;
