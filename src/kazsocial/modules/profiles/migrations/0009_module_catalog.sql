-- 0009_module_catalog: the database knows which option, input and network
-- belong to a module. add_module and remove_module check the caller's
-- lists against that catalogue. A missing dependency, an empty required
-- input list and another module's option are refused, and nothing is written.

create table profile_module_catalog (
    id uuid primary key,
    module_id text not null,
    kind text not null check (kind in ('option', 'input', 'network', 'profile')),
    entry_id text not null,
    profile_id text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (module_id, kind, entry_id, profile_id)
);
create trigger profile_module_catalog_touch before update on profile_module_catalog
    for each row execute function kazsocial_touch_updated_at();
create trigger profile_module_catalog_rule
    before insert or update or delete on profile_module_catalog
    for each row execute function kazsocial_guard_rule_table();
create trigger profile_module_catalog_truncate
    before truncate on profile_module_catalog
    for each statement execute function kazsocial_guard_rule_truncate();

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
                    || coalesce(maximum::text, '') || '|' || value_type || '|'
                    || coalesce(array_to_string(choices, ','), ''),
                E'\n' order by key)
            from setting_bounds), '')
        || E'\n---\n' ||
        coalesce((
            select string_agg(action_id || '|' || module_id, E'\n' order by action_id)
            from public_actions), '')
        || E'\n---\n' ||
        coalesce((
            select string_agg(
                module_id || '|' || kind || '|' || entry_id || '|' || profile_id,
                E'\n' order by module_id, kind, entry_id, profile_id)
            from profile_module_catalog), '')
    );
$$;

create or replace function kazsocial_rules_from_installer()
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
    return ctx like '%kazsocial_install_rules(jsonb,jsonb,jsonb,jsonb,jsonb,jsonb)%';
end;
$$;

drop function kazsocial_install_rules(jsonb, jsonb, jsonb, jsonb, jsonb);

create function kazsocial_install_rules(
    p_locks jsonb, p_requires jsonb, p_bounds jsonb, p_public jsonb,
    p_modules jsonb, p_catalog jsonb)
    returns void
    language plpgsql
    as $$
begin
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
    insert into setting_bounds (id, key, minimum, maximum, value_type)
    select gen_random_uuid(), item->>'key',
           (item->>'minimum')::integer, (item->>'maximum')::integer,
           coalesce(item->>'value_type', 'integer')
    from jsonb_array_elements(coalesce(p_bounds, '[]'::jsonb)) item;
    insert into public_actions (id, action_id, module_id)
    select gen_random_uuid(), item->>'action_id', item->>'module_id'
    from jsonb_array_elements(coalesce(p_public, '[]'::jsonb)) item;
    insert into profile_module_catalog (id, module_id, kind, entry_id, profile_id)
    select gen_random_uuid(), item->>'module_id', item->>'kind',
           item->>'entry_id', coalesce(item->>'profile_id', '')
    from jsonb_array_elements(coalesce(p_catalog, '[]'::jsonb)) item;
    insert into profile_rule_installs (id, digest, modules)
    values (gen_random_uuid(), kazsocial_rules_digest(), kazsocial_rules_modules(p_modules));
end;
$$;

create function kazsocial_addition_catalog_problem(
    p_tenant uuid, p_module text, p_modules text[], p_options text[],
    p_options_off text[], p_settings jsonb, p_inputs text[], p_profile text,
    p_stored jsonb)
    returns void
    language plpgsql
    as $$
declare
    missing_id text;
    chosen text;
    profile_count integer;
begin
    if p_module <> all(coalesce(p_modules, array[]::text[])) then
        raise exception '%', format(
            'Module %s is missing a module it requires. Name that module in this addition. الوحدة %s ينقصها وحدة تحتاج إليها. سمّ تلك الوحدة في هذه الإضافة.',
            p_module, p_module);
    end if;
    with recursive needed as (
        select profile_module_requires.requires_id as module_id
        from profile_module_requires
        where profile_module_requires.module_id = any(coalesce(p_modules, array[]::text[]))
        union
        select edge.requires_id
        from profile_module_requires as edge
        join needed on needed.module_id = edge.module_id
    )
    select needed.module_id into missing_id
    from needed
    where needed.module_id <> all(coalesce(p_modules, array[]::text[]))
      and not exists (
          select 1 from profile_modules
          where tenant_id = p_tenant and module_id = needed.module_id and enabled
      )
    limit 1;
    if missing_id is not null then
        raise exception '%', format(
            'Module %s is missing a module it requires. Name that module in this addition. الوحدة %s ينقصها وحدة تحتاج إليها. سمّ تلك الوحدة في هذه الإضافة.',
            missing_id, missing_id);
    end if;
    select named.option_id into missing_id
    from (
        select unnest(
            coalesce(p_options, array[]::text[])
            || coalesce(p_options_off, array[]::text[])
        ) as option_id
    ) as named
    where not exists (
        select 1 from profile_module_catalog
        where kind = 'option'
          and entry_id = named.option_id
          and module_id = any(coalesce(p_modules, array[]::text[]))
    )
    limit 1;
    if missing_id is not null then
        raise exception '%', format(
            'Option %s is not an option of a module in this addition. Leave it out. الخيار %s ليس خيارا لوحدة في هذه الإضافة. اتركه.',
            missing_id, missing_id);
    end if;
    chosen := p_profile;
    if chosen is null then
        select count(*) into profile_count
        from profile_module_catalog
        where module_id = p_module and kind = 'profile';
        if profile_count = 1 then
            select entry_id into chosen
            from profile_module_catalog
            where module_id = p_module and kind = 'profile';
        elsif profile_count > 1 then
            raise exception '%', format(
                'Module %s ships more than one profile. Name the profile. الوحدة %s تشحن أكثر من ملف. سمّ الملف.',
                p_module, p_module);
        end if;
    elsif not exists (
        select 1 from profile_module_catalog
        where module_id = p_module and kind = 'profile' and entry_id = chosen
    ) then
        raise exception '%', format(
            'Profile %s is not a profile of module %s. Use the profile that module ships. الملف %s ليس ملفا للوحدة %s. استخدم الملف الذي تشحنه الوحدة.',
            chosen, p_module, chosen, p_module);
    end if;
    if chosen is null then
        return;
    end if;
    select entry_id into missing_id
    from profile_module_catalog
    where module_id = p_module and kind = 'input' and profile_id = chosen
      and not exists (
          select 1 from jsonb_array_elements(coalesce(p_stored, '[]'::jsonb)) as present(row)
          where present.row->>'key' = profile_module_catalog.entry_id
      )
      and not (coalesce(p_settings, '{}'::jsonb) ? entry_id)
    limit 1;
    if missing_id is not null then
        raise exception '%', format(
            'The installer must supply %s before this module can be added. يجب على المثبّت تقديم %s قبل إضافة هذه الوحدة.',
            missing_id, missing_id);
    end if;
    if exists (
        select entry_id from profile_module_catalog
        where module_id = p_module and kind = 'input' and profile_id = chosen
        except
        select unnest(coalesce(p_inputs, array[]::text[]))
    ) or exists (
        select unnest(coalesce(p_inputs, array[]::text[]))
        except
        select entry_id from profile_module_catalog
        where module_id = p_module and kind = 'input' and profile_id = chosen
    ) then
        raise exception
            'the required inputs do not match the module profile. المدخلات المطلوبة لا تطابق ملف الوحدة.';
    end if;
end;
$$;

create function kazsocial_removal_catalog_problem(
    p_tenant uuid, p_module text, p_options text[])
    returns void
    language plpgsql
    as $$
declare
    missing_id text;
begin
    select named.option_id into missing_id
    from unnest(coalesce(p_options, array[]::text[])) as named(option_id)
    where not exists (
        select 1 from profile_module_catalog
        where kind = 'option' and module_id = p_module and entry_id = named.option_id
    )
    limit 1;
    if missing_id is not null then
        raise exception '%', format(
            'This removal names an option of another module (%s). Leave it out. هذه الإزالة تسمي خيار وحدة أخرى (%s). اتركه.',
            missing_id, missing_id);
    end if;
    select owned.entry_id into missing_id
    from profile_module_catalog as owned
    join profile_options as row
      on row.tenant_id = p_tenant and row.option_id = owned.entry_id and row.enabled
    where owned.kind = 'option'
      and owned.module_id = p_module
      and not exists (
          select 1 from profile_locks
          where profile_locks.entry_id = owned.entry_id and profile_locks.kind = 'floor'
      )
      and owned.entry_id <> all(coalesce(p_options, array[]::text[]))
    limit 1;
    if missing_id is not null then
        raise exception '%', format(
            'This removal leaves an option of the module enabled (%s). Name every option the module owns. هذه الإزالة تبقي خيار الوحدة مضاء (%s). سمّ كل خيار تملكه الوحدة.',
            missing_id, missing_id);
    end if;
end;
$$;

drop function kazsocial_add_module(uuid, text, text[], text[], text[], jsonb, text[], jsonb);

create function kazsocial_add_module(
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
