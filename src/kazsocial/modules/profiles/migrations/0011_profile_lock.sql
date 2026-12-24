-- 0011_profile_lock: one organisation's profile changes take one lock.
-- add, remove, apply and a deliberate choice take kazsocial_profile_lock
-- before they read what is enabled. A second change waits, then checks
-- again, so a module cannot stay on while a module it requires is off.

create function kazsocial_profile_lock(p_tenant uuid)
    returns void
    language plpgsql
    as $$
begin
    perform pg_advisory_xact_lock(hashtextextended('kazsocial-profile-' || p_tenant::text, 0));
end;
$$;

create or replace function kazsocial_add_module(
    p_tenant uuid, p_module text, p_modules text[], p_options text[],
    p_options_off text[], p_settings jsonb, p_inputs text[], p_installed jsonb,
    p_profile text default null)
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
    perform kazsocial_profile_lock(p_tenant);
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
    ) or exists (
        select 1 from profile_options
        where tenant_id = p_tenant
          and off_cause = 'removal'
          and removed_with = any(coalesce(p_modules, array[]::text[]))
          and option_id = any(coalesce(p_options_off, array[]::text[]))
    ) then
        raise exception 'this addition would turn off a choice the organisation made. Leave that option out, or apply one profile with reset true to start over. هذه الإضافة ستوقف خيارا اتخذته الجهة. اترك ذلك الخيار، أو طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.';
    end if;
    if exists (
        select 1 from profile_options
        where tenant_id = p_tenant and not enabled
          and option_id = any(coalesce(p_options, array[]::text[]))
          and not (
              off_cause = 'organisation'
              or (
                  off_cause = 'removal'
                  and removed_with = any(coalesce(p_modules, array[]::text[]))
              )
          )
    ) then
        raise exception 'the organisation turned this option off. This addition does not turn it on. Apply one profile with reset true to start over. الجهة أوقفت هذا الخيار. هذه الإضافة لا تشغله. طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.';
    end if;
    if exists (
        select 1 from profile_modules
        where tenant_id = p_tenant and not enabled and not kept_floors
          and module_id = any(coalesce(p_modules, array[]::text[]))
    ) then
        raise exception 'the organisation turned this module off. This addition does not turn it on. Apply one profile with reset true to start over. الجهة أوقفت هذه الوحدة. هذه الإضافة لا تشغلها. طبّق ملفا واحدا مع reset بقيمة true للبدء من جديد.';
    end if;
    select exists (
        select 1 from profile_module_catalog
        where kind = 'network'
          and (
              module_id = any(coalesce(p_modules, array[]::text[]))
              or entry_id = any(coalesce(p_options, array[]::text[]))
          )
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
    perform kazsocial_addition_catalog_problem(
        p_tenant, p_module, p_modules, p_options, p_options_off,
        p_settings, p_inputs, p_profile, stored);
    update profile_modules
        set enabled = true, kept_floors = false
        where tenant_id = p_tenant
          and module_id = any(coalesce(p_modules, array[]::text[]))
          and not enabled
          and kept_floors;
    update profile_options
        set enabled = true
        where tenant_id = p_tenant
          and off_cause = 'removal'
          and removed_with = any(coalesce(p_modules, array[]::text[]));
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

create or replace function kazsocial_remove_module(
    p_tenant uuid, p_module text, p_options text[], p_installed jsonb)
    returns void
    language plpgsql
    as $$
begin
    perform kazsocial_require_rules();
    perform kazsocial_profile_lock(p_tenant);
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
    perform kazsocial_removal_catalog_problem(p_tenant, p_module, p_options);
    update profile_options
        set enabled = false, off_cause = 'removal', removed_with = p_module
        where tenant_id = p_tenant
          and option_id = any(coalesce(p_options, array[]::text[]))
          and enabled;
    update profile_modules
        set enabled = false, kept_floors = true
        where tenant_id = p_tenant and module_id = p_module and enabled;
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
    perform kazsocial_profile_lock(p_tenant);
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
