-- 0006_setting_types: a setting value is checked by its declared type.
-- The token pattern is not widened. An email uses the email type.
-- A second profile is refused. The message says to apply one profile
-- with reset true, which replaces every module and option choice.

alter table setting_bounds
    add column value_type text not null default 'integer';

alter table setting_bounds
    add constraint setting_bounds_value_type
    check (value_type in ('token', 'email', 'integer', 'boolean'));

create or replace function kazsocial_rules_digest()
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
                key || '|' || coalesce(minimum::text, '') || '|'
                    || coalesce(maximum::text, '') || '|' || value_type,
                E'\n' order by key)
            from setting_bounds), '')
        || E'\n---\n' ||
        coalesce((
            select string_agg(action_id || '|' || module_id, E'\n' order by action_id)
            from public_actions), '')
    );
$$;

create or replace function kazsocial_guard_setting_bound()
    returns trigger
    language plpgsql
    as $$
declare
    low integer;
    high integer;
    kind text;
    number numeric;
    text_value text;
begin
    perform kazsocial_require_rules();
    select minimum, maximum, value_type into low, high, kind
        from setting_bounds where setting_bounds.key = new.key;
    if not found then
        return new;
    end if;
    if kind = 'email' then
        if jsonb_typeof(new.value) is distinct from 'string' then
            raise exception 'the setting is beyond its floor';
        end if;
        text_value := new.value #>> '{}';
        if text_value !~ '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$' then
            raise exception 'the setting is beyond its floor';
        end if;
        return new;
    end if;
    if kind = 'token' then
        if jsonb_typeof(new.value) is distinct from 'string' then
            raise exception 'the setting is beyond its floor';
        end if;
        text_value := new.value #>> '{}';
        if text_value !~ '^[A-Za-z0-9_.]+$' then
            raise exception 'the setting is beyond its floor';
        end if;
        return new;
    end if;
    if kind = 'boolean' then
        if jsonb_typeof(new.value) is distinct from 'boolean' then
            raise exception 'the setting is beyond its floor';
        end if;
        return new;
    end if;
    if low is null and high is null then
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

create or replace function kazsocial_install_rules(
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
    insert into setting_bounds (id, key, minimum, maximum, value_type)
    select gen_random_uuid(), item->>'key',
           (item->>'minimum')::integer, (item->>'maximum')::integer,
           coalesce(item->>'value_type', 'integer')
    from jsonb_array_elements(coalesce(p_bounds, '[]'::jsonb)) item;
    insert into public_actions (id, action_id, module_id)
    select gen_random_uuid(), item->>'action_id', item->>'module_id'
    from jsonb_array_elements(coalesce(p_public, '[]'::jsonb)) item;
    insert into profile_rule_installs (id, digest, modules)
    values (gen_random_uuid(), kazsocial_rules_digest(), kazsocial_rules_modules(p_modules));
end;
$$;

create or replace function kazsocial_apply_profile(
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
            raise exception 'a profile is already applied. A second profile is refused. Apply one profile with reset true to replace every module and option choice. ملف تعريف مطبّق مسبقا. يُرفض ملف ثان. طبّق ملفا واحدا مع reset لاستبدال كل خيار.';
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
