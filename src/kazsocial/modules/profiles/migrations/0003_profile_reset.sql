-- 0003_profile_reset: applying again is refused unless the caller resets.
-- A reset records the previous profile, version and choices, then replaces them.
-- public_actions is the registry list of public action kinds. Governor reads it
-- through kazsocial_action_is_public and does not keep the list.

create table profile_resets (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    previous_profile_id text not null,
    previous_version text not null,
    choices jsonb not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id)
);
create index profile_resets_tenant_idx on profile_resets (tenant_id, created_at);
create trigger profile_resets_touch before update on profile_resets
    for each row execute function kazsocial_touch_updated_at();
alter table profile_resets enable row level security;
alter table profile_resets force row level security;
create policy profile_resets_tenant on profile_resets using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create table public_actions (
    id uuid primary key,
    action_id text not null unique,
    module_id text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create trigger public_actions_touch before update on public_actions
    for each row execute function kazsocial_touch_updated_at();

create function kazsocial_action_is_public(p_action text)
    returns boolean
    language sql
    stable
    as $$
    select exists (select 1 from public_actions where action_id = p_action);
$$;

drop function kazsocial_apply_profile(uuid, text, text, text[], text[], text[], jsonb);

create function kazsocial_apply_profile(
    p_tenant uuid, p_profile text, p_version text,
    p_modules text[], p_options_on text[], p_options_off text[], p_settings jsonb,
    p_reset boolean)
    returns void
    language plpgsql
    as $$
begin
    if exists (select 1 from profile_installs where tenant_id = p_tenant) then
        if not p_reset then
            raise exception 'a profile is already applied';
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
