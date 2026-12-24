-- 0001_profiles: which profile an organisation applied, and the choices it then owns.
-- Applying writes these rows. The organisation can change them afterwards.
-- A refusal in the loader writes nothing: this function is called only after the checks.

create table profile_installs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    profile_id text not null,
    profile_version text not null,
    applied_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id),
    unique (tenant_id, id)
);
create index profile_installs_tenant_idx on profile_installs (tenant_id, created_at);
create trigger profile_installs_touch before update on profile_installs
    for each row execute function kazsocial_touch_updated_at();
alter table profile_installs enable row level security;
alter table profile_installs force row level security;
create policy profile_installs_tenant on profile_installs using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create table profile_modules (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    module_id text not null,
    enabled boolean not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, module_id),
    unique (tenant_id, id)
);
create index profile_modules_tenant_idx on profile_modules (tenant_id, created_at);
create trigger profile_modules_touch before update on profile_modules
    for each row execute function kazsocial_touch_updated_at();
alter table profile_modules enable row level security;
alter table profile_modules force row level security;
create policy profile_modules_tenant on profile_modules using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create table profile_options (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    option_id text not null,
    enabled boolean not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, option_id),
    unique (tenant_id, id)
);
create index profile_options_tenant_idx on profile_options (tenant_id, created_at);
create trigger profile_options_touch before update on profile_options
    for each row execute function kazsocial_touch_updated_at();
alter table profile_options enable row level security;
alter table profile_options force row level security;
create policy profile_options_tenant on profile_options using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Replace the organisation's profile rows with this set, in one call.
-- Settings are written into tenant_settings and do not remove the
-- organisation's other settings.
create function kazsocial_apply_profile(
    p_tenant uuid, p_profile text, p_version text,
    p_modules text[], p_options_on text[], p_options_off text[], p_settings jsonb)
    returns void
    language plpgsql
    as $$
begin
    delete from profile_options where tenant_id = p_tenant;
    delete from profile_modules where tenant_id = p_tenant;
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
