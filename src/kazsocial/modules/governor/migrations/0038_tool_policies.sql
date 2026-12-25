-- Tool policies: a version on each row, and the reading tools a profile allows.
-- No row still means denied.

alter table tool_policies add column version integer not null default 1;

-- Every writer raises the version, the one that goes through no service too.
create function kazsocial_tool_policy_version()
    returns trigger
    language plpgsql
    as $$
begin
    new.version := old.version + 1;
    return new;
end;
$$;
create trigger tool_policies_version before update on tool_policies
    for each row execute function kazsocial_tool_policy_version();

-- Applying a profile allows the three tools that only read the organisation's own
-- material. A row the organisation already has stays as it is, so a profile never
-- loosens a stricter choice. Nothing that acts outside is ever written here.
create function kazsocial_profile_reading_tools()
    returns trigger
    language plpgsql
    as $$
declare
    name text;
    added uuid;
begin
    foreach name in array array['tool.knowledge_search', 'tool.memory_recall', 'tool.read'] loop
        added := null;
        insert into tool_policies (id, tenant_id, tool, tier, decision)
        values (gen_random_uuid(), new.tenant_id, name, 'safe', 'allow')
        on conflict do nothing
        returning id into added;
        if added is not null then
            perform kazsocial_audit_append(
                new.tenant_id, 'system', null, null, 'agent.tool_policy_saved', 'tool_policy',
                added::text,
                jsonb_build_object('tool', name, 'decision', 'allow', 'profile', new.profile_id),
                null);
        end if;
    end loop;
    return new;
end;
$$;
create trigger profile_installs_reading_tools after insert on profile_installs
    for each row execute function kazsocial_profile_reading_tools();
