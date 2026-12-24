-- 0013_held_reconcile: a held option is off, whatever an earlier install stored.
--
-- Installing rules reconciles existing choices: an enabled row for a held id is
-- turned off. The read path excludes a held id independently of the stored row.
-- A disagreement between the two refuses every read (and so a start), except
-- inside the installer that is reconciling it.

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
          and not exists (
              select 1 from profile_locks
              where entry_id = p_option and kind = 'held'
          )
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

create or replace function kazsocial_require_rules()
    returns void
    language plpgsql
    volatile
    as $$
declare
    stored text;
begin
    select digest into stored from profile_rule_installs;
    if not found then
        raise exception 'the rules are not installed. القواعد غير مثبتة.';
    end if;
    if stored is distinct from kazsocial_rules_digest() then
        raise exception 'the rules do not match what was installed. القواعد لا تطابق ما ثبت.';
    end if;
    if not kazsocial_rules_from_installer() and exists (
        select 1 from profile_options as chosen
        join profile_locks as held
          on held.entry_id = chosen.option_id and held.kind = 'held'
        where chosen.enabled
    ) then
        raise exception 'a held option is enabled. الخيار الموقوف مفعّل.';
    end if;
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
    update profile_options as chosen
        set enabled = false
        where chosen.enabled
          and exists (
              select 1 from profile_locks as held
              where held.entry_id = chosen.option_id and held.kind = 'held'
          );
    if not coalesce(already, false) then
        perform kazsocial_reconcile_unresolved_options();
        update profile_rule_installs set origins_reconciled = true;
    end if;
end;
$$;
