-- 0001_knowledge: Knowledge: collections, documents and their versions, chunks, vectors, approved answers.

-- Collections of documents.
create table kb_collections (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    name text not null,
    description text,
    language text not null default 'both' check (language in ('en', 'ar', 'both')),
    visibility text not null default 'workspace' check (visibility in ('workspace', 'tenant')),
    audience text not null default 'internal' check (audience in ('public', 'internal', 'restricted')),
    chunking text not null default 'structure' check (chunking in ('fixed_tokens', 'sentences', 'structure', 'semantic', 'pages', 'table_rows', 'question_answer')),
    default_expiry_days integer,
    archived boolean not null default false,
    embedding_model text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id)
);
create index kb_collections_tenant_idx on kb_collections (tenant_id, created_at);
create index kb_collections_name_idx on kb_collections (tenant_id, name);
create trigger kb_collections_touch before update on kb_collections
    for each row execute function kazsocial_touch_updated_at();
alter table kb_collections enable row level security;
alter table kb_collections force row level security;
create policy kb_collections_tenant on kb_collections using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Where documents are imported or synced from, with the sync cursor; credentials are vault references.
create table kb_sources (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    collection_id uuid not null,
    kind text not null check (kind in ('upload', 'web_page', 'sitemap', 'rss', 'folder', 'sharepoint', 'google_drive', 'confluence', 'notion', 's3', 'azure_blob', 'google_cloud_storage', 'dropbox', 'box', 'zendesk_guide', 'freshdesk_solutions', 'servicenow_kb', 'github')),
    uri text not null,
    secret_ref_id uuid,
    include text[] not null default '{}',
    exclude text[] not null default '{}',
    sync_every_minutes integer check (sync_every_minutes is null or sync_every_minutes >= 5),
    cursor text,
    max_items integer,
    enabled boolean not null default true,
    last_synced_at timestamptz,
    last_error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, collection_id) references kb_collections (tenant_id, id) on delete cascade,
    foreign key (tenant_id, secret_ref_id) references secret_refs (tenant_id, id) on delete set null (secret_ref_id)
);
create index kb_sources_tenant_idx on kb_sources (tenant_id, created_at);
create index kb_sources_collection_id_idx on kb_sources (tenant_id, collection_id);
create trigger kb_sources_touch before update on kb_sources
    for each row execute function kazsocial_touch_updated_at();
alter table kb_sources enable row level security;
alter table kb_sources force row level security;
create policy kb_sources_tenant on kb_sources using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Each sync of a source, and what it changed.
create table kb_sync_runs (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    source_id uuid not null,
    status text not null default 'running' check (status in ('running', 'succeeded', 'partial', 'failed', 'cancelled')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    items_seen integer not null default 0,
    items_added integer not null default 0,
    items_updated integer not null default 0,
    items_removed integer not null default 0,
    cursor_before text,
    cursor_after text,
    error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, source_id) references kb_sources (tenant_id, id) on delete cascade
);
create index kb_sync_runs_tenant_idx on kb_sync_runs (tenant_id, created_at);
create index kb_sync_runs_source_id_started_at_idx on kb_sync_runs (tenant_id, source_id, started_at);
create trigger kb_sync_runs_touch before update on kb_sync_runs
    for each row execute function kazsocial_touch_updated_at();
alter table kb_sync_runs enable row level security;
alter table kb_sync_runs force row level security;
create policy kb_sync_runs_tenant on kb_sync_runs using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Documents of a collection.
create table kb_documents (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    collection_id uuid not null,
    title text not null,
    source_kind text not null check (source_kind in ('upload', 'web_page', 'sitemap', 'rss', 'folder', 'sharepoint', 'google_drive', 'confluence', 'notion', 's3', 'azure_blob', 'google_cloud_storage', 'dropbox', 'box', 'zendesk_guide', 'freshdesk_solutions', 'servicenow_kb', 'github')),
    format text not null check (format in ('pdf', 'docx', 'doc', 'xlsx', 'xls', 'pptx', 'html', 'markdown', 'txt', 'csv', 'json', 'rtf', 'odt', 'ods', 'odp', 'eml', 'epub', 'image')),
    source_id uuid,
    source_item_id text,
    source_url text,
    media_object_id uuid,
    language text,
    status text not null default 'pending' check (status in ('pending', 'parsing', 'indexed', 'failed', 'quarantined', 'expired', 'archived')),
    expires_at timestamptz,
    owner_id uuid,
    current_version integer not null default 1,
    uploaded_by uuid,
    error_code text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, collection_id) references kb_collections (tenant_id, id) on delete cascade,
    foreign key (tenant_id, source_id) references kb_sources (tenant_id, id) on delete set null (source_id),
    foreign key (tenant_id, media_object_id) references media_objects (tenant_id, id) on delete set null (media_object_id),
    foreign key (tenant_id, uploaded_by) references members (tenant_id, id) on delete set null (uploaded_by)
);
create index kb_documents_tenant_idx on kb_documents (tenant_id, created_at);
create index kb_documents_collection_id_status_idx on kb_documents (tenant_id, collection_id, status);
create trigger kb_documents_touch before update on kb_documents
    for each row execute function kazsocial_touch_updated_at();
alter table kb_documents enable row level security;
alter table kb_documents force row level security;
create policy kb_documents_tenant on kb_documents using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Each version of a document.
create table kb_document_versions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    document_id uuid not null,
    version integer not null,
    sha256 text not null,
    media_object_id uuid,
    media_key text not null,
    mime_type text not null,
    created_by uuid,
    note text not null default '',
    size_bytes bigint,
    page_count integer,
    parser text,
    extracted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, document_id, version),
    unique (tenant_id, id),
    foreign key (tenant_id, document_id) references kb_documents (tenant_id, id) on delete cascade,
    foreign key (tenant_id, media_object_id) references media_objects (tenant_id, id) on delete set null (media_object_id)
);
create index kb_document_versions_tenant_idx on kb_document_versions (tenant_id, created_at);
create trigger kb_document_versions_touch before update on kb_document_versions
    for each row execute function kazsocial_touch_updated_at();
alter table kb_document_versions enable row level security;
alter table kb_document_versions force row level security;
create policy kb_document_versions_tenant on kb_document_versions using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Passages of a document version, folded for search.
create table kb_chunks (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    document_id uuid not null,
    document_version_id uuid not null,
    seq integer not null,
    body text not null,
    body_folded text not null,
    language text,
    token_count integer,
    page integer,
    heading_path text[] not null default '{}',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, document_version_id, seq),
    unique (tenant_id, id),
    foreign key (tenant_id, document_version_id) references kb_document_versions (tenant_id, id) on delete cascade
);
create index kb_chunks_tenant_idx on kb_chunks (tenant_id, created_at);
create index kb_chunks_words_idx on kb_chunks using gin (to_tsvector('simple', body_folded));
create trigger kb_chunks_touch before update on kb_chunks
    for each row execute function kazsocial_touch_updated_at();
alter table kb_chunks enable row level security;
alter table kb_chunks force row level security;
create policy kb_chunks_tenant on kb_chunks using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Embeddings of passages (pgvector).
create table kb_vectors (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    chunk_id uuid not null,
    model text not null,
    dimensions integer not null check (dimensions > 0),
    embedding vector not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, chunk_id, model),
    check (vector_dims(embedding) = dimensions),
    unique (tenant_id, id),
    foreign key (tenant_id, chunk_id) references kb_chunks (tenant_id, id) on delete cascade
);
create index kb_vectors_tenant_idx on kb_vectors (tenant_id, created_at);
create trigger kb_vectors_touch before update on kb_vectors
    for each row execute function kazsocial_touch_updated_at();
alter table kb_vectors enable row level security;
alter table kb_vectors force row level security;
create policy kb_vectors_tenant on kb_vectors using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Answers the organisation approved, per language.
create table approved_answers (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    workspace_id uuid,
    questions text[] not null,
    questions_folded text[] not null,
    answer_en text not null,
    answer_ar text not null,
    tags text[] not null default '{}',
    approved_by uuid not null,
    approved_at timestamptz not null,
    valid_until timestamptz,
    source_document_id uuid,
    state text not null default 'draft' check (state in ('draft', 'approved', 'retired', 'expired')),
    version integer not null default 1,
    collection_id uuid,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete set null (workspace_id),
    foreign key (tenant_id, approved_by) references members (tenant_id, id) on delete restrict,
    foreign key (tenant_id, source_document_id) references kb_documents (tenant_id, id) on delete set null (source_document_id)
);
create index approved_answers_tenant_idx on approved_answers (tenant_id, created_at);
create index approved_answers_questions_idx on approved_answers using gin (questions);
create index approved_answers_questions_folded_idx on approved_answers using gin (questions_folded);
create trigger approved_answers_touch before update on approved_answers
    for each row execute function kazsocial_touch_updated_at();
alter table approved_answers enable row level security;
alter table approved_answers force row level security;
create policy approved_answers_tenant on approved_answers using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);
