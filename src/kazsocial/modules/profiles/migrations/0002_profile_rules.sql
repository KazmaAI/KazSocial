-- 0002_profile_rules: the rules hold after a profile is applied.
-- A floor is not a row. profile_locks names floors and held options.
-- profile_module_requires names what an enabled module still needs.
-- setting_bounds names the numeric floor of a setting.
-- The installer fills all three from the registries and the manifests.
-- This file does not name those ids.

create table profile_locks (
    id uuid primary key,
    entry_id text not null unique,
    module_id text not null,
    kind text not null check (kind in ('floor', 'held')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create trigger profile_locks_touch before update on profile_locks
    for each row execute function kazsocial_touch_updated_at();

create table profile_module_requires (
    id uuid primary key,
    module_id text not null,
    requires_id text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (module_id, requires_id)
);
create trigger profile_module_requires_touch before update on profile_module_requires
    for each row execute function kazsocial_touch_updated_at();

create table setting_bounds (
    id uuid primary key,
    key text not null unique,
    minimum integer,
    maximum integer,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create trigger setting_bounds_touch before update on setting_bounds
    for each row execute function kazsocial_touch_updated_at();

-- True when the organisation turned the option on, or it is a floor of a module
-- the organisation has on. A floor has no profile_options row.
create function kazsocial_option_enabled(p_tenant uuid, p_option text)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from profile_options
        where tenant_id = p_tenant and option_id = p_option and enabled
    ) or exists (
        select 1 from profile_locks
        join profile_modules
          on profile_modules.tenant_id = p_tenant
         and profile_modules.module_id = profile_locks.module_id
         and profile_modules.enabled
        where profile_locks.entry_id = p_option
          and profile_locks.kind = 'floor'
    );
$$;

create function kazsocial_guard_profile_option()
    returns trigger
    language plpgsql
    as $$
declare
    locked text;
    wanted text;
begin
    if tg_op = 'DELETE' then
        wanted := old.option_id;
    else
        wanted := new.option_id;
    end if;
    select kind into locked from profile_locks where profile_locks.entry_id = wanted;
    if locked = 'floor' then
        raise exception 'a floor is not a choice';
    end if;
    if locked = 'held' and tg_op <> 'DELETE' and new.enabled then
        raise exception 'this option stays off until its platform answers';
    end if;
    if tg_op = 'DELETE' then
        return old;
    end if;
    return new;
end;
$$;

create trigger profile_options_lock before insert or update or delete on profile_options
    for each row execute function kazsocial_guard_profile_option();

create function kazsocial_guard_profile_module()
    returns trigger
    language plpgsql
    as $$
begin
    if tg_op = 'INSERT' then
        return new;
    end if;
    if tg_op = 'UPDATE' and new.enabled and new.module_id = old.module_id then
        return new;
    end if;
    if exists (
        select 1
        from profile_module_requires
        join profile_modules as other
          on other.tenant_id = old.tenant_id
         and other.module_id = profile_module_requires.module_id
         and other.enabled
         and other.id is distinct from old.id
        where profile_module_requires.requires_id = old.module_id
    ) then
        raise exception 'a module cannot be turned off while another module requires it';
    end if;
    if tg_op = 'DELETE' then
        return old;
    end if;
    return new;
end;
$$;

create trigger profile_modules_require before insert or update or delete on profile_modules
    for each row execute function kazsocial_guard_profile_module();

-- The same bounds the profile validator uses. A value past them is refused
-- here, so the stored choice cannot lie. The read cap in conversations stays.
create function kazsocial_guard_setting_bound()
    returns trigger
    language plpgsql
    as $$
declare
    low integer;
    high integer;
    number numeric;
begin
    select minimum, maximum into low, high
        from setting_bounds where setting_bounds.key = new.key;
    if not found or (low is null and high is null) then
        return new;
    end if;
    if jsonb_typeof(new.value) is distinct from 'number' then
        raise exception 'the setting is beyond its floor';
    end if;
    number := (new.value #>> '{}')::numeric;
    if number <> trunc(number)
       or (high is not null and number > high)
       or (low is not null and number < low) then
        raise exception 'the setting is beyond its floor';
    end if;
    return new;
end;
$$;

create trigger tenant_settings_bound before insert or update on tenant_settings
    for each row execute function kazsocial_guard_setting_bound();

-- Replace the organisation's rows. Modules are removed from the leaves inward,
-- so a module is not deleted while another enabled module still requires it.
-- The caller passes choices, not floors.
create or replace function kazsocial_apply_profile(
    p_tenant uuid, p_profile text, p_version text,
    p_modules text[], p_options_on text[], p_options_off text[], p_settings jsonb)
    returns void
    language plpgsql
    as $$
begin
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
