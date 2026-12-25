-- Organisation-wide records have no workspace; every change of a behaviour record
-- is a version with the member who made it, and the database sees to it.

alter table personas alter column workspace_id drop not null;
alter table brand_voices alter column workspace_id drop not null;
alter table stances alter column workspace_id drop not null;
alter table reply_styles alter column workspace_id drop not null;
alter table response_templates alter column workspace_id drop not null;

-- Occasions staff confirmed or wrote down.
create table behaviour_occasions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    kind text not null check (kind in ('ramadan', 'eid_al_fitr', 'eid_al_adha', 'day_of_arafah', 'hijri_new_year', 'national_day', 'public_holiday', 'mourning', 'election', 'custom')),
    name_en text not null,
    name_ar text not null,
    starts_on date not null,
    ends_on date not null check (ends_on >= starts_on),
    country text,
    tone_note_en text,
    tone_note_ar text,
    archived boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete cascade
);
create index behaviour_occasions_tenant_idx on behaviour_occasions (tenant_id, starts_on);
create trigger behaviour_occasions_touch before update on behaviour_occasions
    for each row execute function kazsocial_touch_updated_at();
alter table behaviour_occasions enable row level security;
alter table behaviour_occasions force row level security;
create policy behaviour_occasions_tenant on behaviour_occasions using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Every version of every behaviour record. Only added to.
create table behaviour_versions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    record_kind text not null check (record_kind in ('personas', 'brand_voices', 'stances', 'reply_styles', 'response_templates', 'behaviour_occasions')),
    record_id uuid not null,
    version integer not null,
    snapshot jsonb not null,
    changed_by uuid not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, record_kind, record_id, version),
    unique (tenant_id, id)
);
create index behaviour_versions_tenant_idx on behaviour_versions (tenant_id, created_at);
create trigger behaviour_versions_append_only before update or delete on behaviour_versions
    for each row execute function kazsocial_refuse_change();
create trigger behaviour_versions_no_truncate before truncate on behaviour_versions
    for each statement execute function kazsocial_refuse_change();
alter table behaviour_versions enable row level security;
alter table behaviour_versions force row level security;
create policy behaviour_versions_tenant on behaviour_versions using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create function kazsocial_behaviour_version()
    returns trigger
    language plpgsql
    as $$
declare
    v_member text := coalesce(current_setting('kazsocial.behaviour_member', true), '');
begin
    -- A deleted member leaves their name off a record: that changes no behaviour.
    if TG_OP = 'UPDATE' and to_jsonb(NEW) - array['updated_at', 'approved_by', 'declared_by']
            = to_jsonb(OLD) - array['updated_at', 'approved_by', 'declared_by'] then
        return NEW;
    end if;
    if v_member = '' then
        raise exception 'Behaviour changes only by a member. لا يتغير السلوك إلا بيد عضو.'
            using errcode = 'insufficient_privilege';
    end if;
    insert into behaviour_versions (id, tenant_id, record_kind, record_id, version, snapshot, changed_by)
        select gen_random_uuid(), NEW.tenant_id, TG_TABLE_NAME, NEW.id,
               coalesce(max(v.version), 0) + 1, to_jsonb(NEW), v_member::uuid
        from behaviour_versions v
        where v.tenant_id = NEW.tenant_id and v.record_kind = TG_TABLE_NAME and v.record_id = NEW.id;
    return NEW;
end
$$;
create trigger personas_version after insert or update on personas
    for each row execute function kazsocial_behaviour_version();
create trigger brand_voices_version after insert or update on brand_voices
    for each row execute function kazsocial_behaviour_version();
create trigger stances_version after insert or update on stances
    for each row execute function kazsocial_behaviour_version();
create trigger reply_styles_version after insert or update on reply_styles
    for each row execute function kazsocial_behaviour_version();
create trigger response_templates_version after insert or update on response_templates
    for each row execute function kazsocial_behaviour_version();
create trigger behaviour_occasions_version after insert or update on behaviour_occasions
    for each row execute function kazsocial_behaviour_version();
