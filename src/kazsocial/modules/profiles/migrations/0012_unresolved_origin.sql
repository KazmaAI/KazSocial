-- 0012_unresolved_origin: an upgrade from a 0007 removal keeps its origin.
-- 0007 turned a removed module's options off and did not record why.
-- 0008 then called every disabled option the organisation's own off.
-- Where the module is still removed, that origin cannot be known. Those
-- options stay off, with off_cause unresolved and removed_with naming the
-- module. An option on a module that stayed on remains the organisation's.
-- The first install_rules after this migration does the classification
-- once. A later install does not do it again. add_module does not turn
-- an unresolved option on. A deliberate choice does, and only that option.

alter table profile_options drop constraint profile_options_off_cause;
alter table profile_options add constraint profile_options_off_cause check (
    (enabled and off_cause is null and removed_with is null)
    or (not enabled and off_cause = 'organisation' and removed_with is null)
    or (not enabled and off_cause = 'removal' and removed_with is not null)
    or (not enabled and off_cause = 'unresolved' and removed_with is not null)
);

create or replace function kazsocial_guard_option_off_cause()
    returns trigger
    language plpgsql
    as $$
begin
    if new.enabled then
        new.off_cause := null;
        new.removed_with := null;
        return new;
    end if;
    if new.off_cause = 'removal' or new.off_cause = 'unresolved' then
        if new.removed_with is null or new.removed_with !~ '^[A-Za-z0-9_.]+$' then
            raise exception 'a removal must name the module. الإزالة يجب أن تسمي الوحدة.';
        end if;
        return new;
    end if;
    new.off_cause := 'organisation';
    new.removed_with := null;
    return new;
end;
$$;

alter table profile_rule_installs
    add column origins_reconciled boolean not null default false;

-- One pass. A removed module's organisation-off options become unresolved.
-- An option whose module is still on is left as the organisation's choice.
create function kazsocial_reconcile_unresolved_options()
    returns void
    language plpgsql
    as $$
begin
    if exists (
        select 1 from profile_rule_installs where origins_reconciled
    ) then
        return;
    end if;
    update profile_options as opt
        set off_cause = 'unresolved', removed_with = owned.module_id
        from profile_module_catalog as owned
        where owned.kind = 'option'
          and owned.entry_id = opt.option_id
          and not opt.enabled
          and opt.off_cause = 'organisation'
          and exists (
              select 1 from profile_modules as mod
              where mod.tenant_id = opt.tenant_id
                and mod.module_id = owned.module_id
                and not mod.enabled
                and mod.kept_floors
          );
end;
$$;

create or replace function kazsocial_install_rules(
    p_locks jsonb, p_requires jsonb, p_bounds jsonb, p_public jsonb,
    p_modules jsonb, p_catalog jsonb)
    returns void
    language plpgsql
    as $$
declare
    already boolean;
begin
    select origins_reconciled into already from profile_rule_installs;
    delete from profile_locks;
    delete from profile_module_requires;
    delete from setting_bounds;
    delete from public_actions;
    delete from profile_module_catalog;
    delete from profile_rule_installs;
    insert into profile_locks (id, entry_id, module_id, kind)
    select gen_random_uuid(), item->>'entry_id', item->>'module_id', item->>'kind'
    from jsonb_array_elements(coalesce(p_locks, '[]'::jsonb)) item;
    insert into profile_module_requires (id, module_id, requires_id)
    select gen_random_uuid(), item->>'module_id', item->>'requires_id'
    from jsonb_array_elements(coalesce(p_requires, '[]'::jsonb)) item;
    insert into setting_bounds (id, key, minimum, maximum, value_type, choices)
    select gen_random_uuid(), item->>'key',
           (item->>'minimum')::integer, (item->>'maximum')::integer,
           coalesce(item->>'value_type', 'integer'),
           coalesce((
               select array_agg(choice order by choice)
               from jsonb_array_elements_text(
                   coalesce(item->'choices', '[]'::jsonb)) as choice
           ), '{}')
    from jsonb_array_elements(coalesce(p_bounds, '[]'::jsonb)) item;
    insert into public_actions (id, action_id, module_id)
    select gen_random_uuid(), item->>'action_id', item->>'module_id'
    from jsonb_array_elements(coalesce(p_public, '[]'::jsonb)) item;
    insert into profile_module_catalog (id, module_id, kind, entry_id, profile_id)
    select gen_random_uuid(), item->>'module_id', item->>'kind',
           item->>'entry_id', coalesce(item->>'profile_id', '')
    from jsonb_array_elements(coalesce(p_catalog, '[]'::jsonb)) item;
    insert into profile_rule_installs (id, digest, modules, origins_reconciled)
    values (
        gen_random_uuid(), kazsocial_rules_digest(), kazsocial_rules_modules(p_modules),
        coalesce(already, false));
    if not coalesce(already, false) then
        perform kazsocial_reconcile_unresolved_options();
        update profile_rule_installs set origins_reconciled = true;
    end if;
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
              or off_cause = 'unresolved'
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
    -- A profile off is the same kind of choice apply stores: disabled, and
    -- the guard records off_cause organisation. A later addition does not
    -- turn that row on. An option this addition also turns on is left on.
    insert into profile_options (id, tenant_id, option_id, enabled)
        select gen_random_uuid(), p_tenant, chosen.option_id, false
        from unnest(coalesce(p_options_off, array[]::text[])) as chosen(option_id)
        where chosen.option_id <> all(coalesce(p_options, array[]::text[]))
          and not exists (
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

