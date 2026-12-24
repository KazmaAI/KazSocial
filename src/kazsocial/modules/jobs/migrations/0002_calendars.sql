-- 0002_calendars: Calendars: Gregorian and Hijri (Umm al-Qura) calendars and their days (moved from the legacy 0009_calendars).

-- Holiday calendars per country, Gregorian or Hijri, with the weekend days (0 is Monday).
create table calendars (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name_en text not null,
    name_ar text not null,
    country_code text check (country_code ~ '^[A-Z]{2}$'),
    system text not null default 'gregorian' check (system in ('gregorian', 'hijri_umm_al_qura', 'hijri_civil', 'hijri_tabular', 'hijri_announced')),
    source text not null default 'table' check (source in ('builtin', 'python_holidays', 'ics', 'table')),
    source_url text,
    weekend_days smallint[] not null default '{4,5}',
    is_default boolean not null default false,
    refreshed_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name_en),
    unique (tenant_id, id)
);
create index calendars_tenant_idx on calendars (tenant_id, created_at);
create index calendars_country_code_idx on calendars (tenant_id, country_code);
create trigger calendars_touch before update on calendars
    for each row execute function kazsocial_touch_updated_at();
alter table calendars enable row level security;
alter table calendars force row level security;
create policy calendars_tenant on calendars using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Holidays, weekends and working-day overrides, with their Hijri date.
create table calendar_days (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    calendar_id uuid not null,
    day date not null,
    kind text not null check (kind in ('holiday', 'weekend', 'working_override', 'observance')),
    name_en text,
    name_ar text,
    hijri_year integer,
    hijri_month integer check (hijri_month between 1 and 12),
    hijri_day integer check (hijri_day between 1 and 30),
    confirmed boolean not null default false,
    source text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, calendar_id, day, kind),
    unique (tenant_id, id),
    foreign key (tenant_id, calendar_id) references calendars (tenant_id, id) on delete cascade
);
create index calendar_days_tenant_idx on calendar_days (tenant_id, created_at);
create index calendar_days_day_idx on calendar_days (tenant_id, day);
create trigger calendar_days_touch before update on calendar_days
    for each row execute function kazsocial_touch_updated_at();
alter table calendar_days enable row level security;
alter table calendar_days force row level security;
create policy calendar_days_tenant on calendar_days using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
