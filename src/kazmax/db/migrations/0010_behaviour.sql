-- 0010_behaviour: Behaviour: personas, voice, stances, subject policies, styles, templates, quiet hours.

-- Who the agent speaks as, per workspace or X account.
create table personas (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    x_account_id uuid,
    name text not null,
    description text,
    language_policy text not null default 'match_author' check (language_policy in ('match_author', 'en', 'ar', 'both')),
    instructions text not null default '',
    active boolean not null default true,
    version integer not null default 1,
    approved_by uuid,
    approved_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, workspace_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, x_account_id) references x_accounts (tenant_id, id) on delete set null (x_account_id),
    foreign key (tenant_id, approved_by) references members (tenant_id, id) on delete set null (approved_by)
);
create index personas_tenant_idx on personas (tenant_id, created_at);
create trigger personas_touch before update on personas
    for each row execute function kazmax_touch_updated_at();
alter table personas enable row level security;
alter table personas force row level security;
create policy personas_tenant on personas using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Tone, vocabulary and examples of the brand.
create table brand_voices (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    persona_id uuid,
    name text not null,
    tone text[] not null default '{}',
    do_list text[] not null default '{}',
    dont_list text[] not null default '{}',
    vocabulary jsonb not null default '{}',
    examples jsonb not null default '[]',
    language text not null default 'both' check (language in ('en', 'ar', 'both')),
    dialect text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, persona_id) references personas (tenant_id, id) on delete set null (persona_id)
);
create index brand_voices_tenant_idx on brand_voices (tenant_id, created_at);
create trigger brand_voices_touch before update on brand_voices
    for each row execute function kazmax_touch_updated_at();
alter table brand_voices enable row level security;
alter table brand_voices force row level security;
create policy brand_voices_tenant on brand_voices using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Declared subjects and views, so the agent never invents an opinion.
create table stances (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    persona_id uuid,
    subject text not null,
    subject_folded text not null,
    view_en text,
    view_ar text,
    source text,
    declared_by uuid,
    valid_from timestamptz,
    valid_to timestamptz,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, persona_id) references personas (tenant_id, id) on delete set null (persona_id),
    foreign key (tenant_id, declared_by) references members (tenant_id, id) on delete set null (declared_by)
);
create index stances_tenant_idx on stances (tenant_id, created_at);
create index stances_subject_folded_idx on stances (tenant_id, subject_folded);
create trigger stances_touch before update on stances
    for each row execute function kazmax_touch_updated_at();
alter table stances enable row level security;
alter table stances force row level security;
create policy stances_tenant on stances using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- How replies are written per account.
create table reply_styles (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    x_account_id uuid,
    name text not null,
    max_length integer,
    emoji_policy text not null default 'sparing' check (emoji_policy in ('none', 'sparing', 'free')),
    hashtag_policy text not null default 'none' check (hashtag_policy in ('none', 'sparing', 'free')),
    mention_policy text,
    sign_off text,
    language_policy text not null default 'match_author' check (language_policy in ('match_author', 'en', 'ar', 'both')),
    rules jsonb not null default '{}',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, x_account_id) references x_accounts (tenant_id, id) on delete set null (x_account_id)
);
create index reply_styles_tenant_idx on reply_styles (tenant_id, created_at);
create trigger reply_styles_touch before update on reply_styles
    for each row execute function kazmax_touch_updated_at();
alter table reply_styles enable row level security;
alter table reply_styles force row level security;
create policy reply_styles_tenant on reply_styles using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);

-- Approved answers to reuse, per language.
create table response_templates (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    name text not null,
    language text not null check (language in ('en', 'ar')),
    body text not null,
    variables text[] not null default '{}',
    category text,
    active boolean not null default true,
    approved_by uuid,
    approved_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, workspace_id, name, language),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, approved_by) references members (tenant_id, id) on delete set null (approved_by)
);
create index response_templates_tenant_idx on response_templates (tenant_id, created_at);
create trigger response_templates_touch before update on response_templates
    for each row execute function kazmax_touch_updated_at();
alter table response_templates enable row level security;
alter table response_templates force row level security;
create policy response_templates_tenant on response_templates using (tenant_id = current_setting('kazmax.tenant_id')::uuid) with check (tenant_id = current_setting('kazmax.tenant_id')::uuid);
