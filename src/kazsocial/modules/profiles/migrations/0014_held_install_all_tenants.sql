-- 0014_held_install_all_tenants: reconcile every organisation, refuse one at a time.
--
-- profile_options has forced row security: an ordinary owner role sees one
-- organisation's rows, the one in kazsocial.tenant_id. The held-option update in
-- kazsocial_install_rules therefore reconciled one organisation (or none), and
-- the disagreement check in kazsocial_require_rules saw the same single
-- organisation as superuser it saw every organisation, so one organisation's
-- bad row stopped another's start.
--
-- The installer walks the tenants (the tenants table has no row security),
-- binds each one in turn, and reconciles that organisation's rows through the
-- same policy. The start check reports only the current organisation's
-- disagreement. Row security is not changed or bypassed.

create or replace function kazsocial_require_rules()
    returns void
    language plpgsql
    volatile
    as $$
declare
    stored text;
    here uuid := nullif(current_setting('kazsocial.tenant_id', true), '')::uuid;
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
          and (here is null or chosen.tenant_id = here)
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
    org uuid;
    previous text := current_setting('kazsocial.tenant_id', true);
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
    for org in select kazsocial_tenant_ids() loop
        perform set_config('kazsocial.tenant_id', org::text, true);
        update profile_options as chosen
            set enabled = false
            where chosen.enabled
              and chosen.tenant_id = org
              and exists (
                  select 1 from profile_locks as held
                  where held.entry_id = chosen.option_id and held.kind = 'held'
              );
        if not coalesce(already, false) then
            perform kazsocial_reconcile_unresolved_options();
        end if;
    end loop;
    perform set_config('kazsocial.tenant_id', coalesce(previous, ''), true);
    if not coalesce(already, false) then
        update profile_rule_installs set origins_reconciled = true;
    end if;
end;
$$;
