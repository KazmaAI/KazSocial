-- 0001_behaviour: Behaviour: personas, voice, stances, subject policies, styles, templates, quiet hours.

-- Who the agent speaks as, per workspace or X account.
create table personas (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    account_id uuid,
    name text not null,
    description_en text,
    description_ar text,
    account_ids uuid[] not null default '{}',
    brand_voice_id uuid,
    default_language text,
    reply_language text not null default 'match_asker' check (reply_language in ('match_asker', 'account_default', 'english', 'arabic', 'both')),
    dialect_reply text not null default 'always_msa' check (dialect_reply in ('always_msa', 'light_gulf', 'mirror_asker')),
    formality text not null default 'neutral' check (formality in ('formal', 'neutral', 'friendly')),
    automation_disclosure_en text,
    automation_disclosure_ar text,
    archived boolean not null default false,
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
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id),
    foreign key (tenant_id, approved_by) references members (tenant_id, id) on delete set null (approved_by)
);
create index personas_tenant_idx on personas (tenant_id, created_at);
create trigger personas_touch before update on personas
    for each row execute function kazsocial_touch_updated_at();
alter table personas enable row level security;
alter table personas force row level security;
create policy personas_tenant on personas using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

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
    guidelines_en text,
    guidelines_ar text,
    preferred_words text[] not null default '{}',
    avoided_words text[] not null default '{}',
    emoji text not null default 'sparing' check (emoji in ('none', 'sparing', 'free')),
    hashtags text not null default 'approved_only' check (hashtags in ('none', 'approved_only', 'free')),
    approved_hashtags text[] not null default '{}',
    links text not null default 'allowlist_only' check (links in ('none', 'allowlist_only', 'any_safe')),
    link_allowlist text[] not null default '{}',
    signature text not null default '',
    occasion text check (occasion in ('ramadan', 'eid_al_fitr', 'eid_al_adha', 'day_of_arafah', 'hijri_new_year', 'national_day', 'public_holiday', 'mourning', 'election', 'custom')),
    archived boolean not null default false,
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
    for each row execute function kazsocial_touch_updated_at();
alter table brand_voices enable row level security;
alter table brand_voices force row level security;
create policy brand_voices_tenant on brand_voices using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Declared subjects and views, so the agent never invents an opinion.
create table stances (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    persona_id uuid,
    subject text not null,
    subject_folded text not null,
    terms text[] not null default '{}',
    view_en text,
    view_ar text,
    source text,
    disclosure text check (disclosure in ('state', 'guide_only', 'decline')),
    archived boolean not null default false,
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
    for each row execute function kazsocial_touch_updated_at();
alter table stances enable row level security;
alter table stances force row level security;
create policy stances_tenant on stances using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- How replies are written per account.
create table reply_styles (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    account_id uuid,
    name text not null,
    max_length integer,
    length text not null default 'short' check (length in ('short', 'medium', 'thread')),
    formality text not null default 'neutral' check (formality in ('formal', 'neutral', 'friendly')),
    address_by_name boolean not null default false,
    archived boolean not null default false,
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
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete set null (account_id)
);
create index reply_styles_tenant_idx on reply_styles (tenant_id, created_at);
create trigger reply_styles_touch before update on reply_styles
    for each row execute function kazsocial_touch_updated_at();
alter table reply_styles enable row level security;
alter table reply_styles force row level security;
create policy reply_styles_tenant on reply_styles using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Approved answers to reuse, per language.
create table response_templates (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid not null,
    name text not null,
    kind text check (kind in ('reply', 'holding_statement', 'apology', 'move_to_private', 'disclaimer', 'greeting', 'closing', 'automation_disclosure')),
    text_en text not null,
    text_ar text not null,
    occasion text check (occasion in ('ramadan', 'eid_al_fitr', 'eid_al_adha', 'day_of_arafah', 'hijri_new_year', 'national_day', 'public_holiday', 'mourning', 'election', 'custom')),
    archived boolean not null default false,
    variables text[] not null default '{}',
    category text,
    active boolean not null default true,
    approved_by uuid,
    approved_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, workspace_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete restrict,
    foreign key (tenant_id, approved_by) references members (tenant_id, id) on delete set null (approved_by)
);
create index response_templates_tenant_idx on response_templates (tenant_id, created_at);
create trigger response_templates_touch before update on response_templates
    for each row execute function kazsocial_touch_updated_at();
alter table response_templates enable row level security;
alter table response_templates force row level security;
create policy response_templates_tenant on response_templates using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
