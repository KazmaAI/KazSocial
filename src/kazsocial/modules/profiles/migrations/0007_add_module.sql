-- 0007_add_module: add one module to an organisation that already has a profile.
-- The addition inserts rows. It does not update or delete a choice that is
-- already there. A value that would change, a held option, a loosened floor,
-- a missing input or a module that is not installed refuses the whole call.
-- Removing a module turns its options off and keeps its floors on the rows
-- that remain. It does not delete the organisation's data.

alter table profile_modules
    add column kept_floors boolean not null default false;

alter table setting_bounds
    add column choices text[] not null default '{}';

-- The bound and type check, shared by the setting trigger and by an addition.
-- The text is the one the trigger already raises. Callers add what to do.
create function kazsocial_setting_problem(p_key text, p_value jsonb)
    returns text
    language plpgsql
    stable
    as $$
declare
    low integer;
    high integer;
    kind text;
    number numeric;
    text_value text;
    picked text[];
begin
    select minimum, maximum, value_type, choices into low, high, kind, picked
        from setting_bounds where setting_bounds.key = p_key;
    if not found then
        return null;
    end if;
    if kind = 'email' then
        if jsonb_typeof(p_value) is distinct from 'string' then
            return 'the setting is beyond its floor';
        end if;
        text_value := p_value #>> '{}';
        if text_value !~ '^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$' then
            return 'the setting is beyond its floor';
        end if;
        return null;
    end if;
    if kind = 'token' then
        if jsonb_typeof(p_value) is distinct from 'string' then
            return 'the setting is beyond its floor';
        end if;
        text_value := p_value #>> '{}';
        if text_value !~ '^[A-Za-z0-9_.]+$' then
            return 'the setting is beyond its floor';
        end if;
        if coalesce(cardinality(picked), 0) > 0 and not (text_value = any(picked)) then
            return 'the setting is beyond its floor';
        end if;
        return null;
    end if;
    if kind = 'boolean' then
        if jsonb_typeof(p_value) is distinct from 'boolean' then
            return 'the setting is beyond its floor';
        end if;
        return null;
    end if;
    if jsonb_typeof(p_value) is distinct from 'number' then
        return 'the setting is beyond its floor';
    end if;
    number := (p_value #>> '{}')::numeric;
    if number <> trunc(number)
       or (high is not null and number > high)
       or (low is not null and number < low) then
        return 'the setting is beyond its floor';
    end if;
    return null;
end;
$$;

create or replace function kazsocial_guard_setting_bound()
    returns trigger
    language plpgsql
    as $$
declare
    problem text;
begin
    perform kazsocial_require_rules();
    problem := kazsocial_setting_problem(new.key, new.value);
    if problem is not null then
        raise exception '%', problem;
    end if;
    return new;
end;
$$;

-- A floor of a removed module still answers, so removal does not loosen it.
-- A module that was never on has no row, and its floors stay off.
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
         and (profile_modules.enabled or profile_modules.kept_floors)
        where profile_locks.entry_id = p_option
          and profile_locks.kind = 'floor'
    );
end;
$$;

create function kazsocial_add_module(
    p_tenant uuid, p_module text, p_modules text[], p_options text[],
    p_options_off text[], p_settings jsonb, p_inputs text[], p_installed jsonb)
    returns void
    language plpgsql
    as $$
declare
    item record;
    problem text;
    missing_id text;
    adds_network boolean;
    stored jsonb;
begin
    perform kazsocial_require_rules();
    stored := kazsocial_tenant_settings_json(p_tenant);
    if (select modules from profile_rule_installs)
        is distinct from kazsocial_rules_modules(p_installed) then
        raise exception 'the rules were installed for other modules. ثبتت القواعد لوحدات أخرى.';
    end if;
    if not exists (select 1 from profile_installs where tenant_id = p_tenant) then
        raise exception 'apply a profile before adding a module. Reset starts over and replaces every choice. طبّق ملفا قبل إضافة وحدة. reset يبدأ من جديد ويستبدل كل خيار.';
    end if;
    if not exists (
        select 1 from jsonb_array_elements(coalesce(p_installed, '[]'::jsonb)) as installed
        where installed->>'id' = p_module
    ) then
        raise exception '%', format(
            'Module %s is not installed. Install it before adding it. الوحدة %s غير مثبتة. ثبتها قبل إضافتها.',
            p_module, p_module);
    end if;
    select candidate.module_id into missing_id
        from unnest(coalesce(p_modules, array[]::text[])) as candidate(module_id)
        where not exists (
            select 1 from jsonb_array_elements(coalesce(p_installed, '[]'::jsonb)) as installed
            where installed->>'id' = candidate.module_id
        )
        limit 1;
    if missing_id is not null then
        raise exception '%', format(
            'Module %s is not installed. Install it before adding it. الوحدة %s غير مثبتة. ثبتها قبل إضافتها.',
            missing_id, missing_id);
    end if;
    if exists (
        select 1 from profile_locks
        where kind = 'floor'
          and (entry_id = any(coalesce(p_options, array[]::text[]))
            or entry_id = any(coalesce(p_options_off, array[]::text[])))
    ) then
        raise exception 'a floor is not a choice and cannot be loosened. Leave it out of this addition. القاعدة ليست خيارا ولا يمكن تخفيفها. اتركها خارج هذه الإضافة.';
    end if;
    if exists (
        select 1 from profile_locks
        where kind = 'held' and entry_id = any(coalesce(p_options, array[]::text[]))
    ) then
        raise exception 'a held option stays off. Do not turn it on in this addition. الخيار الموقوف يبقى متوقفا. لا تشغله في هذه الإضافة.';
    end if;
    select needed.item into missing_id
        from unnest(coalesce(p_inputs, array[]::text[])) as needed(item)
        where not exists (
            select 1 from jsonb_array_elements(stored) as present(row)
            where present.row->>'key' = needed.item
        )
          and not (coalesce(p_settings, '{}'::jsonb) ? needed.item)
        limit 1;
    if missing_id is not null then
        raise exception '%', format(
            'The installer must supply %s before this module can be added. يجب على المثبّت تقديم %s قبل إضافة هذه الوحدة.',
            missing_id, missing_id);
    end if;
    for item in select key, value from jsonb_each(coalesce(p_settings, '{}'::jsonb))
    loop
        problem := kazsocial_setting_problem(item.key, item.value);
        if problem is not null then
            raise exception '%', format(
                'The setting %s is beyond its floor. Use a value inside the floor or leave the key out. الإعداد %s يتجاوز قاعدته. استخدم قيمة داخل القاعدة أو اترك المفتاح.',
                item.key, item.key);
        end if;
        if exists (
            select 1 from jsonb_array_elements(stored) as present(row)
            where present.row->>'key' = item.key
              and (present.row->'value') is distinct from item.value
        ) then
            raise exception '%', format(
                'The organisation already set %s. Leave it out of this addition, or apply one profile with reset true to start over. الجهة ضبطت %s مسبقا. اتركه خارج هذه الإضافة، أو طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.',
                item.key, item.key);
        end if;
    end loop;
    if exists (
        select 1 from profile_options
        where tenant_id = p_tenant and enabled
          and option_id = any(coalesce(p_options_off, array[]::text[]))
    ) then
        raise exception 'this addition would turn off a choice the organisation made. Leave that option out, or apply one profile with reset true to start over. هذه الإضافة ستوقف خيارا اتخذته الجهة. اترك ذلك الخيار، أو طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.';
    end if;
    if exists (
        select 1 from profile_options
        where tenant_id = p_tenant and not enabled
          and option_id = any(coalesce(p_options, array[]::text[]))
    ) then
        raise exception 'the organisation turned this option off. This addition does not turn it on. Apply one profile with reset true to start over. الجهة أوقفت هذا الخيار. هذه الإضافة لا تشغله. طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.';
    end if;
    if exists (
        select 1 from profile_modules
        where tenant_id = p_tenant and not enabled
          and module_id = any(coalesce(p_modules, array[]::text[]))
    ) then
        raise exception 'the organisation turned this module off. This addition does not turn it on. Apply one profile with reset true to start over. الجهة أوقفت هذه الوحدة. هذه الإضافة لا تشغلها. طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.';
    end if;
    select exists (
        select 1 from unnest(coalesce(p_modules, array[]::text[])) as candidate(module_id)
        where candidate.module_id like 'networks.%' or candidate.module_id like '%.network'
    ) or exists (
        select 1 from unnest(coalesce(p_options, array[]::text[])) as chosen(option_id)
        where chosen.option_id like '%.network'
    ) into adds_network;
    if adds_network and (
        not (
            exists (
                select 1 from jsonb_array_elements(stored) as present(row)
                where present.row->>'key' = 'governor.circuit.default'
            )
            or coalesce(p_settings, '{}'::jsonb) ? 'governor.circuit.default'
        )
        or not (
            exists (
                select 1 from jsonb_array_elements(stored) as present(row)
                where present.row->>'key' = 'governor.public_approval'
            )
            or coalesce(p_settings, '{}'::jsonb) ? 'governor.public_approval'
        )
    ) then
        raise exception 'adding a network must set governor.circuit.default and governor.public_approval, or the organisation must already have set them. إضافة شبكة يجب أن تضبط governor.circuit.default و governor.public_approval، أو أن تكون الجهة قد ضبطتهما.';
    end if;
    insert into profile_modules (id, tenant_id, module_id, enabled)
        select gen_random_uuid(), p_tenant, candidate.module_id, true
        from unnest(coalesce(p_modules, array[]::text[])) as candidate(module_id)
        where not exists (
            select 1 from profile_modules as existing
            where existing.tenant_id = p_tenant and existing.module_id = candidate.module_id
        );
    insert into profile_options (id, tenant_id, option_id, enabled)
        select gen_random_uuid(), p_tenant, chosen.option_id, true
        from unnest(coalesce(p_options, array[]::text[])) as chosen(option_id)
        where not exists (
            select 1 from profile_options as existing
            where existing.tenant_id = p_tenant and existing.option_id = chosen.option_id
        );
    insert into tenant_settings (id, tenant_id, key, value)
        select gen_random_uuid(), p_tenant, incoming.key, incoming.value
        from jsonb_each(coalesce(p_settings, '{}'::jsonb)) as incoming(key, value)
        where not exists (
            select 1 from jsonb_array_elements(stored) as present(row)
            where present.row->>'key' = incoming.key
        );
end;
$$;

-- Turns the module off and turns off the options the caller names.
-- No delete. kept_floors stays true so the module's floors still answer.
create function kazsocial_remove_module(
    p_tenant uuid, p_module text, p_options text[], p_installed jsonb)
    returns void
    language plpgsql
    as $$
begin
    perform kazsocial_require_rules();
    if (select modules from profile_rule_installs)
        is distinct from kazsocial_rules_modules(p_installed) then
        raise exception 'the rules were installed for other modules. ثبتت القواعد لوحدات أخرى.';
    end if;
    if not exists (select 1 from profile_installs where tenant_id = p_tenant) then
        raise exception 'apply a profile before removing a module. طبّق ملفا قبل إزالة وحدة.';
    end if;
    if exists (
        select 1 from profile_locks
        where kind = 'floor' and entry_id = any(coalesce(p_options, array[]::text[]))
    ) then
        raise exception 'a floor is not a choice and cannot be loosened. Leave it out of this removal. القاعدة ليست خيارا ولا يمكن تخفيفها. اتركها خارج هذه الإزالة.';
    end if;
    if not exists (
        select 1 from profile_modules
        where tenant_id = p_tenant and module_id = p_module and enabled
    ) then
        raise exception 'the module is not on. Leave it, or apply one profile with reset true to start over. هذه الوحدة ليست مضاءة. اتركها، أو طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.';
    end if;
    if exists (
        select 1
        from profile_module_requires
        join profile_modules as other
          on other.tenant_id = p_tenant
         and other.module_id = profile_module_requires.module_id
         and other.enabled
         and other.module_id is distinct from p_module
        where profile_module_requires.requires_id = p_module
    ) then
        raise exception 'a module cannot be turned off while another module requires it. Leave it on. لا يمكن إيقاف الوحدة بينما وحدة أخرى تحتاج إليها. اتركها مضاءة.';
    end if;
    update profile_options
        set enabled = false
        where tenant_id = p_tenant
          and option_id = any(coalesce(p_options, array[]::text[]))
          and enabled;
    update profile_modules
        set enabled = false, kept_floors = true
        where tenant_id = p_tenant and module_id = p_module and enabled;
end;
$$;
