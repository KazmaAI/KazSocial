-- Deleting a workspace takes its collections and approved answers with it. Setting
-- workspace_id to null would have given one team's knowledge to the whole organisation.
alter table kb_collections drop constraint kb_collections_tenant_id_workspace_id_fkey;
alter table kb_collections add constraint kb_collections_tenant_id_workspace_id_fkey
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete cascade;
alter table approved_answers drop constraint approved_answers_tenant_id_workspace_id_fkey;
alter table approved_answers add constraint approved_answers_tenant_id_workspace_id_fkey
    foreign key (tenant_id, workspace_id) references workspaces (tenant_id, id) on delete cascade;

-- Files of deleted document versions, until the object store has removed them. A trigger
-- fills it, so that a delete by a foreign key is caught too.
create table kb_file_deletions (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    media_key text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, media_key),
    unique (tenant_id, id)
);
create index kb_file_deletions_tenant_idx on kb_file_deletions (tenant_id, updated_at);
create trigger kb_file_deletions_touch before update on kb_file_deletions
    for each row execute function kazsocial_touch_updated_at();
alter table kb_file_deletions enable row level security;
alter table kb_file_deletions force row level security;
create policy kb_file_deletions_tenant on kb_file_deletions using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create function kazsocial_queue_kb_file()
    returns trigger
    language plpgsql
    as $$
begin
    insert into kb_file_deletions (id, tenant_id, media_key)
        values (gen_random_uuid(), OLD.tenant_id, OLD.media_key)
        on conflict (tenant_id, media_key) do nothing;
    return OLD;
end
$$;
create trigger kb_document_versions_queue_file after delete on kb_document_versions
    for each row execute function kazsocial_queue_kb_file();
