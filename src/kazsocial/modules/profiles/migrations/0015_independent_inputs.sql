-- 0015_independent_inputs: an addition enables only the selected profile's
-- closure, plus a module that brings its own profile and that profile's inputs.
-- The catalogue records the modules a profile names. SQL computes the closure
-- from those rows and from profile_module_requires. A module outside that
-- closure is an independent addition: it needs exactly one profile, and every
-- input of that profile must already be stored or be in this call's settings.
-- Anything else is refused, and nothing is written.

alter table profile_module_catalog drop constraint profile_module_catalog_kind_check;
alter table profile_module_catalog add constraint profile_module_catalog_kind_check
    check (kind in ('option', 'input', 'network', 'profile', 'member'));

-- The module, the modules its profile names, and every module those require.
create function kazsocial_profile_member_closure(p_owner text, p_profile text)
    returns table (module_id text)
    language sql
    stable
    as $$
    with recursive walk as (
        select seed.module_id
        from (
            select p_owner as module_id
            where p_owner is not null and p_owner <> ''
            union
            select catalog.entry_id
            from profile_module_catalog as catalog
            where p_profile is not null
              and p_profile <> ''
              and catalog.module_id = p_owner
              and catalog.kind = 'member'
              and catalog.profile_id = p_profile
        ) as seed
        union
        select edge.requires_id
        from profile_module_requires as edge
        join walk on walk.module_id = edge.module_id
    )
    select distinct walk.module_id from walk
    $$;

-- Modules in the call that the selected profile does not explain.
create function kazsocial_refuse_independent_modules(
    p_module text, p_profile text, p_modules text[], p_settings jsonb, p_stored jsonb)
    returns void
    language plpgsql
    as $$
declare
    permitted text[] := array[]::text[];
    extra text;
    extra_profile text;
    profile_count integer;
    missing_id text;
    step integer;
begin
    select coalesce(array_agg(distinct closure.module_id), array[]::text[])
        into permitted
        from kazsocial_profile_member_closure(p_module, p_profile) as closure;
    if p_module is not null and p_module <> all(permitted) then
        permitted := permitted || array[p_module];
    end if;
    for step in 1..greatest(coalesce(cardinality(p_modules), 0), 1) loop
        extra := null;
        select candidate.module_id into extra
        from unnest(coalesce(p_modules, array[]::text[])) as candidate(module_id)
        where candidate.module_id <> all(permitted)
          and not exists (
              select 1
              from profile_module_requires as edge
              where edge.requires_id = candidate.module_id
                and edge.module_id = any(coalesce(p_modules, array[]::text[]))
                and edge.module_id <> all(permitted)
          )
        limit 1;
        exit when extra is null;
        select count(*)::integer, min(catalog.entry_id)
            into profile_count, extra_profile
        from profile_module_catalog as catalog
        where catalog.module_id = extra and catalog.kind = 'profile';
        if profile_count = 0 then
            raise exception '%', format(
                'Module %s is not part of this addition''s profile and ships no profile. Leave it out, or add it on its own. الوحدة %s ليست جزءا من ملف هذه الإضافة ولا تشحن ملفا. اتركها، أو أضفها وحدها.',
                extra, extra);
        elsif profile_count > 1 then
            raise exception '%', format(
                'Module %s is not part of this addition''s profile and ships more than one profile. Add it on its own and name the profile. الوحدة %s ليست جزءا من ملف هذه الإضافة وتشحن أكثر من ملف. أضفها وحدها وسمّ الملف.',
                extra, extra);
        end if;
        missing_id := null;
        select catalog.entry_id into missing_id
        from profile_module_catalog as catalog
        where catalog.module_id = extra
          and catalog.kind = 'input'
          and catalog.profile_id = extra_profile
          and not exists (
              select 1
              from jsonb_array_elements(coalesce(p_stored, '[]'::jsonb)) as present(row)
              where present.row->>'key' = catalog.entry_id
          )
          and not (coalesce(p_settings, '{}'::jsonb) ? catalog.entry_id)
        limit 1;
        if missing_id is not null then
            raise exception '%', format(
                'The installer must supply %s before this module can be added. يجب على المثبّت تقديم %s قبل إضافة هذه الوحدة.',
                missing_id, missing_id);
        end if;
        permitted := permitted || coalesce((
            select array_agg(distinct closure.module_id)
            from kazsocial_profile_member_closure(extra, extra_profile) as closure
        ), array[]::text[]);
    end loop;
    extra := null;
    select candidate.module_id into extra
    from unnest(coalesce(p_modules, array[]::text[])) as candidate(module_id)
    where candidate.module_id <> all(permitted)
    limit 1;
    if extra is not null then
        raise exception '%', format(
            'Module %s is not part of this addition''s profile and ships no profile. Leave it out, or add it on its own. الوحدة %s ليست جزءا من ملف هذه الإضافة ولا تشحن ملفا. اتركها، أو أضفها وحدها.',
            extra, extra);
    end if;
end;
$$;

create or replace function kazsocial_addition_catalog_problem(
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
    if chosen is not null then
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
    end if;
    perform kazsocial_refuse_independent_modules(
        p_module, chosen, p_modules, p_settings, p_stored);
end;
$$;
