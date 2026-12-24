-- 0004_rule_install: the rules fail closed.
-- One global row records that install_rules ran, when, the digest of the four
-- sets, and the module ids and versions those sets came from.
-- A direct change to the sets is refused. A missing row refuses every read
-- and write that would otherwise trust the sets. The strict answer is to
-- raise: an option is not treated as allowed, an action is not treated as
-- private, and private text is not given a cap.

create table profile_rule_installs (
    id uuid primary key,
    installed_at timestamptz not null default now(),
    digest text not null,
    modules jsonb not null,
    single boolean not null default true check (single),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (single)
);
create trigger profile_rule_installs_touch before update on profile_rule_installs
    for each row execute function kazsocial_touch_updated_at();

create function kazsocial_rules_digest()
    returns text
    language sql
    stable
    as $$
    select md5(
        coalesce((
            select string_agg(entry_id || '|' || module_id || '|' || kind, E'\n'
                              order by entry_id, kind)
            from profile_locks), '')
        || E'\n---\n' ||
        coalesce((
            select string_agg(module_id || '|' || requires_id, E'\n'
                              order by module_id, requires_id)
            from profile_module_requires), '')
        || E'\n---\n' ||
        coalesce((
            select string_agg(
                key || '|' || coalesce(minimum::text, '') || '|' || coalesce(maximum::text, ''),
                E'\n' order by key)
            from setting_bounds), '')
        || E'\n---\n' ||
        coalesce((
            select string_agg(action_id || '|' || module_id, E'\n' order by action_id)
            from public_actions), '')
    );
$$;

create function kazsocial_rules_modules(p_modules jsonb)
    returns jsonb
    language sql
    immutable
    as $$
    select coalesce(jsonb_agg(
        jsonb_build_object('id', item->>'id', 'version', item->>'version')
        order by item->>'id'), '[]'::jsonb)
    from jsonb_array_elements(coalesce(p_modules, '[]'::jsonb)) item;
$$;

create function kazsocial_require_rules()
    returns void
    language plpgsql
    stable
    as $$
begin
    if not exists (select 1 from profile_rule_installs) then
        raise exception 'the rules are not installed. القواعد غير مثبتة.';
    end if;
end;
$$;

-- True only while kazsocial_install_rules is the caller. A client cannot forge
-- the exception context. Depth is not used: a function is not a trigger.
create function kazsocial_rules_from_installer()
    returns boolean
    language plpgsql
    as $$
declare
    ctx text;
begin
    begin
        raise exception 'kazsocial-stack';
    exception when others then
        get stacked diagnostics ctx = pg_exception_context;
    end;
    return ctx like '%kazsocial_install_rules(jsonb,jsonb,jsonb,jsonb,jsonb)%';
end;
$$;

create function kazsocial_guard_rule_table()
    returns trigger
    language plpgsql
    as $$
begin
    if not kazsocial_rules_from_installer() then
        raise exception
            'the rules are changed only by installing them. لا تغير القواعد إلا بتثبيتها.';
    end if;
    if tg_op = 'DELETE' then
        return old;
    end if;
    return new;
end;
$$;

create trigger profile_locks_rule before insert or update or delete on profile_locks
    for each row execute function kazsocial_guard_rule_table();
create trigger profile_module_requires_rule
    before insert or update or delete on profile_module_requires
    for each row execute function kazsocial_guard_rule_table();
create trigger setting_bounds_rule before insert or update or delete on setting_bounds
    for each row execute function kazsocial_guard_rule_table();
create trigger public_actions_rule before insert or update or delete on public_actions
    for each row execute function kazsocial_guard_rule_table();
create trigger profile_rule_installs_rule
    before insert or update or delete on profile_rule_installs
    for each row execute function kazsocial_guard_rule_table();

-- Replaces all four sets and the install row, or raises and leaves them.
create function kazsocial_install_rules(
    p_locks jsonb, p_requires jsonb, p_bounds jsonb, p_public jsonb, p_modules jsonb)
    returns void
    language plpgsql
    as $$
begin
    delete from profile_locks;
    delete from profile_module_requires;
    delete from setting_bounds;
    delete from public_actions;
    delete from profile_rule_installs;
    insert into profile_locks (id, entry_id, module_id, kind)
    select gen_random_uuid(), item->>'entry_id', item->>'module_id', item->>'kind'
    from jsonb_array_elements(coalesce(p_locks, '[]'::jsonb)) item;
    insert into profile_module_requires (id, module_id, requires_id)
    select gen_random_uuid(), item->>'module_id', item->>'requires_id'
    from jsonb_array_elements(coalesce(p_requires, '[]'::jsonb)) item;
    insert into setting_bounds (id, key, minimum, maximum)
    select gen_random_uuid(), item->>'key',
           (item->>'minimum')::integer, (item->>'maximum')::integer
    from jsonb_array_elements(coalesce(p_bounds, '[]'::jsonb)) item;
    insert into public_actions (id, action_id, module_id)
    select gen_random_uuid(), item->>'action_id', item->>'module_id'
    from jsonb_array_elements(coalesce(p_public, '[]'::jsonb)) item;
    insert into profile_rule_installs (id, digest, modules)
    values (gen_random_uuid(), kazsocial_rules_digest(), kazsocial_rules_modules(p_modules));
end;
$$;

create or replace function kazsocial_option_enabled(p_tenant uuid, p_option text)
    returns boolean
    language plpgsql
    stable
    as $$
begin
    perform kazsocial_require_rules();
    return exists (
        select 1 from profile_options
        where tenant_id = p_tenant and option_id = p_option and enabled
    ) or exists (
        select 1 from profile_locks
        join profile_modules
          on profile_modules.tenant_id = p_tenant
         and profile_modules.module_id = profile_locks.module_id
         and profile_modules.enabled
        where profile_locks.entry_id = p_option
          and profile_locks.kind = 'floor'
    );
end;
$$;

create or replace function kazsocial_action_is_public(p_action text)
    returns boolean
    language plpgsql
    stable
    as $$
begin
    perform kazsocial_require_rules();
    return exists (select 1 from public_actions where action_id = p_action);
end;
$$;

create or replace function kazsocial_guard_profile_option()
    returns trigger
    language plpgsql
    as $$
declare
    locked text;
    wanted text;
begin
    perform kazsocial_require_rules();
    if tg_op = 'DELETE' then
        wanted := old.option_id;
    else
        wanted := new.option_id;
    end if;
    select kind into locked from profile_locks where profile_locks.entry_id = wanted;
    if locked = 'floor' then
        raise exception 'a floor is not a choice';
    end if;
    if locked = 'held' and tg_op <> 'DELETE' and new.enabled then
        raise exception 'this option stays off until its platform answers';
    end if;
    if tg_op = 'DELETE' then
        return old;
    end if;
    return new;
end;
$$;

create or replace function kazsocial_guard_profile_module()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_require_rules();
    if tg_op = 'INSERT' then
        return new;
    end if;
    if tg_op = 'UPDATE' and new.enabled and new.module_id = old.module_id then
        return new;
    end if;
    if exists (
        select 1
        from profile_module_requires
        join profile_modules as other
          on other.tenant_id = old.tenant_id
         and other.module_id = profile_module_requires.module_id
         and other.enabled
         and other.id is distinct from old.id
        where profile_module_requires.requires_id = old.module_id
    ) then
        raise exception 'a module cannot be turned off while another module requires it';
    end if;
    if tg_op = 'DELETE' then
        return old;
    end if;
    return new;
end;
$$;

create or replace function kazsocial_guard_setting_bound()
    returns trigger
    language plpgsql
    as $$
declare
    low integer;
    high integer;
    number numeric;
begin
    perform kazsocial_require_rules();
    select minimum, maximum into low, high
        from setting_bounds where setting_bounds.key = new.key;
    if not found or (low is null and high is null) then
        return new;
    end if;
    if jsonb_typeof(new.value) is distinct from 'number' then
        raise exception 'the setting is beyond its floor';
    end if;
    number := (new.value #>> '{}')::numeric;
    if number <> trunc(number)
       or (high is not null and number > high)
       or (low is not null and number < low) then
        raise exception 'the setting is beyond its floor';
    end if;
    return new;
end;
$$;

drop function kazsocial_apply_profile(uuid, text, text, text[], text[], text[], jsonb, boolean);

create function kazsocial_apply_profile(
    p_tenant uuid, p_profile text, p_version text,
    p_modules text[], p_options_on text[], p_options_off text[], p_settings jsonb,
    p_reset boolean, p_installed jsonb)
    returns void
    language plpgsql
    as $$
begin
    perform kazsocial_require_rules();
    if (select modules from profile_rule_installs)
        is distinct from kazsocial_rules_modules(p_installed) then
        raise exception 'the rules were installed for other modules. ثبتت القواعد لوحدات أخرى.';
    end if;
    if exists (select 1 from profile_installs where tenant_id = p_tenant) then
        if not p_reset then
            raise exception 'a profile is already applied';
        end if;
        insert into profile_resets (
            id, tenant_id, previous_profile_id, previous_version, choices)
        select gen_random_uuid(), p_tenant, profile_id, profile_version,
            jsonb_build_object(
                'modules', coalesce((
                    select jsonb_agg(jsonb_build_object(
                        'module_id', module_id, 'enabled', enabled) order by module_id)
                    from profile_modules where tenant_id = p_tenant), '[]'::jsonb),
                'options', coalesce((
                    select jsonb_agg(jsonb_build_object(
                        'option_id', option_id, 'enabled', enabled) order by option_id)
                    from profile_options where tenant_id = p_tenant), '[]'::jsonb),
                'settings', kazsocial_tenant_settings_json(p_tenant))
        from profile_installs
        where tenant_id = p_tenant;
    end if;
    delete from profile_options where tenant_id = p_tenant;
    loop
        delete from profile_modules as chosen
        where chosen.tenant_id = p_tenant
          and not exists (
              select 1
              from profile_module_requires
              join profile_modules as other
                on other.tenant_id = chosen.tenant_id
               and other.module_id = profile_module_requires.module_id
               and other.enabled
               and other.id is distinct from chosen.id
              where profile_module_requires.requires_id = chosen.module_id
          );
        exit when not found;
    end loop;
    if exists (select 1 from profile_modules where tenant_id = p_tenant) then
        raise exception 'a module cannot be turned off while another module requires it';
    end if;
    delete from profile_installs where tenant_id = p_tenant;
    insert into profile_installs (id, tenant_id, profile_id, profile_version)
        values (gen_random_uuid(), p_tenant, p_profile, p_version);
    insert into profile_modules (id, tenant_id, module_id, enabled)
        select gen_random_uuid(), p_tenant, module_id, true
        from unnest(p_modules) as module_id;
    insert into profile_options (id, tenant_id, option_id, enabled)
        select gen_random_uuid(), p_tenant, option_id, true
        from unnest(p_options_on) as option_id;
    insert into profile_options (id, tenant_id, option_id, enabled)
        select gen_random_uuid(), p_tenant, option_id, false
        from unnest(p_options_off) as option_id;
    insert into tenant_settings (id, tenant_id, key, value)
        select gen_random_uuid(), p_tenant, item.key, item.value
        from jsonb_each(coalesce(p_settings, '{}'::jsonb)) as item(key, value)
        on conflict (tenant_id, key) do update set value = excluded.value;
end;
$$;
