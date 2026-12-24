-- 0019_action_visibility: public, private and unknown are three answers.
-- A row is public or private. A missing row is unknown. Unknown is not private.

alter table public_actions
    add column visibility text not null default 'public'
        check (visibility in ('public', 'private'));

create or replace function kazsocial_action_is_public(p_action text)
    returns boolean
    language plpgsql
    stable
    as $$
begin
    perform kazsocial_require_rules();
    return exists (
        select 1 from public_actions
        where action_id = p_action and visibility = 'public'
    );
end;
$$;

create or replace function kazsocial_action_visibility(p_action text)
    returns text
    language plpgsql
    stable
    as $$
declare
    found text;
begin
    perform kazsocial_require_rules();
    select visibility into found from public_actions where action_id = p_action;
    if found is null then
        return 'unknown';
    end if;
    return found;
end;
$$;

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
            select string_agg(
                action_id || '|' || module_id || '|' || visibility,
                E'\n' order by action_id)
            from public_actions), '')
        || E'\n---\n' ||
        coalesce((
            select string_agg(
                module_id || '|' || kind || '|' || entry_id || '|' || profile_id,
                E'\n' order by module_id, kind, entry_id, profile_id)
            from profile_module_catalog), '')
    );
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
    insert into public_actions (id, action_id, module_id, visibility)
    select gen_random_uuid(), item->>'action_id', item->>'module_id',
           coalesce(item->>'visibility', 'public')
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
