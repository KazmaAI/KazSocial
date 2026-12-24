-- 0008_module_return: a module remove_module turned off can come back.
-- kept_floors marks that removal on the module. An option the organisation
-- turned off is a different fact (off_cause organisation). An option
-- remove_module turned off is off_cause removal, and removed_with names the
-- module. add_module turns that module and those options back on. It does
-- not turn on an option the organisation itself turned off.

alter table profile_options
    add column off_cause text,
    add column removed_with text;

update profile_options
    set off_cause = 'organisation'
    where not enabled;

alter table profile_options
    add constraint profile_options_off_cause check (
        (enabled and off_cause is null and removed_with is null)
        or (not enabled and off_cause = 'organisation' and removed_with is null)
        or (not enabled and off_cause = 'removal' and removed_with is not null)
    );

-- An enabled row is not a removal. A disabled row with no removal mark is
-- the organisation's own off, including a profile that stored the option off.
create function kazsocial_guard_option_off_cause()
    returns trigger
    language plpgsql
    as $$
begin
    if new.enabled then
        new.off_cause := null;
        new.removed_with := null;
        return new;
    end if;
    if new.off_cause is distinct from 'removal' then
        new.off_cause := 'organisation';
        new.removed_with := null;
        return new;
    end if;
    if new.removed_with is null or new.removed_with !~ '^[A-Za-z0-9_.]+$' then
        raise exception 'a removal must name the module. الإزالة يجب أن تسمي الوحدة.';
    end if;
    return new;
end;
$$;

create trigger profile_options_off_cause before insert or update on profile_options
    for each row execute function kazsocial_guard_option_off_cause();

-- Turning the module on clears the removal mark, so a later deliberate off
-- is not read as a removal. remove_module sets kept_floors while enabled is false.
create function kazsocial_guard_module_removal()
    returns trigger
    language plpgsql
    as $$
begin
    if new.enabled then
        new.kept_floors := false;
    end if;
    return new;
end;
$$;

create trigger profile_modules_removal before insert or update on profile_modules
    for each row execute function kazsocial_guard_module_removal();

create or replace function kazsocial_add_module(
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
    restoring boolean;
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
    restoring := exists (
        select 1 from profile_modules
        where tenant_id = p_tenant and not enabled and kept_floors
          and module_id = any(coalesce(p_modules, array[]::text[]))
    );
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
    -- A restore names the module profile's options, including one the
    -- organisation turned off. That option stays off. It does not refuse
    -- the return. Any other call that names it refuses and writes nothing.
    if not restoring and exists (
        select 1 from profile_options
        where tenant_id = p_tenant and not enabled
          and option_id = any(coalesce(p_options, array[]::text[]))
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
        set enabled = false, off_cause = 'removal', removed_with = p_module
        where tenant_id = p_tenant
          and option_id = any(coalesce(p_options, array[]::text[]))
          and enabled;
    update profile_modules
        set enabled = false, kept_floors = true
        where tenant_id = p_tenant and module_id = p_module and enabled;
end;
$$;
