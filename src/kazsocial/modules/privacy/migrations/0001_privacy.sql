-- 0001_privacy: Privacy: retention rules, legal holds, data subject requests, consent, deletion receipts,
-- the record of processing activities and the breach register.
-- References to forget_ledger are not kept: those tables belong to higher modules,
-- and references only point down (docs/08-modules.md). The columns stay.

-- Retention per data class.
create table retention_policies (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    data_class text not null check (data_class in ('system', 'organisation', 'members', 'credentials', 'sessions', 'connected_accounts', 'network_content', 'published', 'private_messages', 'network_metrics', 'drafts', 'behaviour', 'approvals', 'agent_traces', 'prompts', 'audience_memory', 'forget_ledger', 'flows', 'knowledge', 'model_usage', 'moderation', 'chat_messages', 'notifications', 'scheduling', 'jobs', 'effects', 'audit', 'privacy_records', 'security', 'events', 'observability', 'metering', 'analytics', 'media', 'plugins', 'evals', 'backups')),
    keep_days integer check (keep_days is null or keep_days >= 0),
    action text not null default 'delete' check (action in ('delete', 'anonymise', 'archive', 'keep')),
    precedence text not null default 'hold_wins' check (precedence in ('hold_wins', 'deletion_wins')),
    legal_basis text,
    law_profile text,
    last_applied_at timestamptz,
    set_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, data_class),
    unique (tenant_id, id),
    foreign key (tenant_id, set_by) references members (tenant_id, id) on delete set null (set_by)
);
create index retention_policies_tenant_idx on retention_policies (tenant_id, created_at);
create trigger retention_policies_touch before update on retention_policies
    for each row execute function kazsocial_touch_updated_at();
alter table retention_policies enable row level security;
alter table retention_policies force row level security;
create policy retention_policies_tenant on retention_policies using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Legal holds on data classes or one subject (identified by a keyed hash).
create table legal_holds (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    reason text not null,
    case_ref text,
    data_classes text[] not null default '{}',
    subject_kind text check (subject_kind in ('audience_person', 'member', 'external_contact')),
    subject_key_hash bytea,
    placed_by uuid,
    placed_at timestamptz not null default now(),
    released_by uuid,
    released_at timestamptz,
    release_reason text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, placed_by) references members (tenant_id, id) on delete set null (placed_by),
    foreign key (tenant_id, released_by) references members (tenant_id, id) on delete set null (released_by)
);
create index legal_holds_tenant_idx on legal_holds (tenant_id, created_at);
create index legal_holds_released_at_idx on legal_holds (tenant_id, released_at);
create index legal_holds_subject_key_hash_idx on legal_holds (tenant_id, subject_key_hash);
create trigger legal_holds_touch before update on legal_holds
    for each row execute function kazsocial_touch_updated_at();
alter table legal_holds enable row level security;
alter table legal_holds force row level security;
create policy legal_holds_tenant on legal_holds using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Requests to access, export, delete, correct, restrict or object.
create table data_subject_requests (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    kind text not null check (kind in ('access', 'export', 'delete', 'rectify', 'restrict', 'object')),
    subject_kind text not null check (subject_kind in ('audience_person', 'member', 'external_contact')),
    subject_key text not null,
    subject_key_hash bytea not null,
    status text not null default 'received' check (status in ('received', 'verifying', 'in_progress', 'completed', 'partially_completed', 'rejected')),
    channel text not null default 'web' check (channel in ('web', 'email', 'api', 'private_message', 'public_post', 'phone', 'letter')),
    received_at timestamptz not null default now(),
    due_at timestamptz not null,
    extended_until timestamptz,
    verified_at timestamptz,
    verified_by uuid,
    handled_by uuid,
    completed_at timestamptz,
    outcome text,
    rejection_reason text,
    law_profile text,
    export_object_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, verified_by) references members (tenant_id, id) on delete set null (verified_by),
    foreign key (tenant_id, handled_by) references members (tenant_id, id) on delete set null (handled_by),
    foreign key (tenant_id, export_object_id) references media_objects (tenant_id, id) on delete set null (export_object_id)
);
create index data_subject_requests_tenant_idx on data_subject_requests (tenant_id, created_at);
create index data_subject_requests_status_due_at_idx on data_subject_requests (tenant_id, status, due_at);
create index data_subject_requests_subject_key_hash_idx on data_subject_requests (tenant_id, subject_key_hash);
create trigger data_subject_requests_touch before update on data_subject_requests
    for each row execute function kazsocial_touch_updated_at();
alter table data_subject_requests enable row level security;
alter table data_subject_requests force row level security;
create policy data_subject_requests_tenant on data_subject_requests using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Consent given and withdrawn; earlier records stay as history.
create table consent_records (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    subject_kind text not null check (subject_kind in ('audience_person', 'member', 'external_contact')),
    subject_key_hash bytea not null,
    purpose text not null,
    granted boolean not null,
    method text not null default 'web_form' check (method in ('web_form', 'chat', 'private_message', 'email', 'contract', 'paper', 'api')),
    evidence_ref text,
    policy_version text,
    recorded_at timestamptz not null default now(),
    withdrawn_at timestamptz,
    recorded_by uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, recorded_by) references members (tenant_id, id) on delete set null (recorded_by)
);
create index consent_records_tenant_idx on consent_records (tenant_id, created_at);
create index consent_records_subject_key_hash_purpose_recorded_at_idx on consent_records (tenant_id, subject_key_hash, purpose, recorded_at);
create trigger consent_records_touch before update on consent_records
    for each row execute function kazsocial_touch_updated_at();
alter table consent_records enable row level security;
alter table consent_records force row level security;
create policy consent_records_tenant on consent_records using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Whether one consent record may hold private text for a digest.
-- The caller passes the digest. This function does not read another module.
create function kazsocial_private_text_consented(
    p_tenant uuid, p_consent uuid, p_digest bytea,
    p_purpose text default 'store_private_text',
    p_not_before timestamptz default null)
    returns boolean
    language sql
    stable
    as $$
    select p_digest is not null and exists (
        select 1
        from consent_records c
        where c.tenant_id = p_tenant
          and c.id = p_consent
          and c.granted
          and c.withdrawn_at is null
          and c.purpose = p_purpose
          and c.subject_kind = 'audience_person'
          and c.subject_key_hash = p_digest
          and (p_not_before is null or c.recorded_at >= p_not_before)
    );
$$;

-- Proof of what a deletion reached, per table, and what a legal hold kept.
create table deletion_receipts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    dsr_id uuid,
    forget_ledger_id uuid,
    reason text not null check (reason in ('dsr', 'retention', 'network_compliance', 'offboarding', 'member_request')),
    data_classes text[] not null default '{}',
    reports jsonb not null,
    held_count integer not null default 0,
    completed_at timestamptz not null,
    digest text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, dsr_id) references data_subject_requests (tenant_id, id) on delete set null (dsr_id)
);
create index deletion_receipts_tenant_idx on deletion_receipts (tenant_id, created_at);
create index deletion_receipts_dsr_id_idx on deletion_receipts (tenant_id, dsr_id);
create trigger deletion_receipts_touch before update on deletion_receipts
    for each row execute function kazsocial_touch_updated_at();
alter table deletion_receipts enable row level security;
alter table deletion_receipts force row level security;
create policy deletion_receipts_tenant on deletion_receipts using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The record of processing activities.
create table processing_records (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    name text not null,
    purpose text not null,
    legal_basis text not null check (legal_basis in ('consent', 'contract', 'legal_obligation', 'vital_interests', 'public_task', 'legitimate_interests')),
    data_classes text[] not null default '{}',
    subject_kinds text[] not null default '{}',
    details jsonb not null default '{}',
    recipients text[] not null default '{}',
    transfers text[] not null default '{}',
    retention text,
    security_measures text,
    controller text,
    processor text,
    dpo_contact text,
    dpia_ref text,
    reviewed_at timestamptz,
    reviewed_by uuid,
    active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, name),
    unique (tenant_id, id),
    foreign key (tenant_id, reviewed_by) references members (tenant_id, id) on delete set null (reviewed_by)
);
create index processing_records_tenant_idx on processing_records (tenant_id, created_at);
create trigger processing_records_touch before update on processing_records
    for each row execute function kazsocial_touch_updated_at();
alter table processing_records enable row level security;
alter table processing_records force row level security;
create policy processing_records_tenant on processing_records using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- The breach register, with the notifications the law profile requires.
create table breach_records (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    detected_at timestamptz not null,
    occurred_from timestamptz,
    occurred_to timestamptz,
    description text not null,
    data_classes text[] not null default '{}',
    subjects_affected integer,
    risk text not null default 'medium' check (risk in ('low', 'medium', 'high')),
    authority_notified_at timestamptz,
    authority_ref text,
    subjects_notified_at timestamptz,
    contained_at timestamptz,
    closed_at timestamptz,
    law_profile text,
    reported_by uuid,
    notes text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, reported_by) references members (tenant_id, id) on delete set null (reported_by)
);
create index breach_records_tenant_idx on breach_records (tenant_id, created_at);
create index breach_records_detected_at_idx on breach_records (tenant_id, detected_at);
create trigger breach_records_touch before update on breach_records
    for each row execute function kazsocial_touch_updated_at();
alter table breach_records enable row level security;
alter table breach_records force row level security;
create policy breach_records_tenant on breach_records using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
