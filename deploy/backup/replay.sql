-- Erases again in a restored database what was erased since the backup. Run by restore.sh, which
-- copies the erasure list into the container first. All of it happens, or none of it.
begin;
set local timezone = 'UTC';
create temp table replay_list (tab text, kind text, pk text, detail jsonb) on commit drop;
create temp table replay_consents (
    id uuid, tenant_id uuid, subject_kind text, subject_key_hash bytea, purpose text,
    method text, recorded_at timestamptz, withdrawn_at timestamptz) on commit drop;
create temp table replay_deletions (
    tenant_id uuid, account_id uuid, external_id text, subject text, kind text,
    network_at timestamptz, platform_at timestamptz, lifted_at timestamptz) on commit drop;
create temp table replay_ledger (
    tenant_id uuid, subject_kind text, subject_hash bytea, keys bytea[], forms text[],
    scope text, person_id uuid, reason text, created_at timestamptz,
    applied_at timestamptz) on commit drop;
\copy replay_deletions from '/tmp/kazsocial-erasures/deletions.csv' with (format csv)
\copy replay_ledger from '/tmp/kazsocial-erasures/ledger.csv' with (format csv)
\copy replay_list from '/tmp/kazsocial-erasures/rows.csv' with (format csv)
\copy replay_consents from '/tmp/kazsocial-erasures/consents.csv' with (format csv)
create index on replay_list (tab, pk);
analyze replay_list;

-- First, everything the list does not name. No trigger or reference check runs here: the list is
-- the finished state the triggers already produced, and append-only tables must lose rows too.
set local session_replication_role = replica;
do $$
declare
    found_table record;
    listed jsonb;
    keys text[];
    pk text;
    cols text;
    said text;
    removed bigint;
    emptied bigint;
begin
    if exists (select 1 from public.tenants) and not exists (
        select 1 from public.tenants t join replay_list r on r.tab = 'tenants' and r.kind = 'row'
            and r.pk = md5(jsonb_build_array(t.id)::text))
    then
        raise exception 'the erasure list names none of the organisations in the backup';
    end if;
    for found_table in
        select c.oid, c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind in ('r', 'p') and not c.relispartition
          and c.relname <> 'schema_migrations'
        order by c.relname
    loop
        select detail into listed from replay_list
            where tab = found_table.relname and kind = 'table';
        if listed is null then
            raise exception 'the erasure list does not name the table %', found_table.relname;
        end if;
        select array_agg(a.attname::text order by array_position(i.indkey::int2[], a.attnum))
            into keys
            from pg_index i
            join pg_attribute a on a.attrelid = i.indrelid and a.attnum = any(i.indkey)
            where i.indrelid = found_table.oid and i.indisprimary;
        if to_jsonb(keys) is distinct from listed then
            raise exception 'the primary key of % differs from the erasure list',
                found_table.relname;
        end if;
        select 'md5(jsonb_build_array(' || string_agg(format('t.%I', k), ', ') || ')::text)'
            into pk from unnest(keys) as k;

        execute format(
            'delete from public.%I as t where not exists (select 1 from replay_list r '
            'where r.tab = %L and r.kind = ''row'' and r.pk = %s)',
            found_table.relname, found_table.relname, pk);
        get diagnostics removed = row_count;

        emptied := 0;
        select string_agg(format('%I', attname), ', ' order by attnum),
               string_agg(format('p.%I', attname), ', ' order by attnum)
            into cols, said
            from pg_attribute
            where attrelid = found_table.oid and attnum > 0 and not attisdropped
              and attgenerated = '' and attidentity <> 'a' and attname::text <> all(keys);
        if cols is not null then
            execute format(
                'update public.%I as t set (%s) = '
                '(select %s from jsonb_populate_record(t, r.detail) as p) '
                'from replay_list r where r.tab = %L and r.kind = ''row'' and r.pk = %s '
                'and exists (select 1 from jsonb_each(r.detail) d '
                'where to_jsonb(t) ? d.key and to_jsonb(t) -> d.key is distinct from d.value)',
                found_table.relname, cols, said, found_table.relname, pk);
            get diagnostics emptied = row_count;
        end if;
        if removed > 0 or emptied > 0 then
            raise notice '%: % rows removed, % emptied or closed again',
                found_table.relname, removed, emptied;
        end if;
    end loop;
end;
$$;
set local session_replication_role = origin;

-- A consent withdrawn since the backup is a new row, which the restored database does not have.
do $$
declare
    said record;
begin
    for said in
        select c.* from replay_consents c join tenants t on t.id = c.tenant_id
    loop
        perform set_config('kazsocial.tenant_id', said.tenant_id::text, true);
        insert into consent_records (id, tenant_id, subject_kind, subject_key_hash, purpose,
            granted, method, recorded_at, withdrawn_at)
            values (said.id, said.tenant_id, said.subject_kind, said.subject_key_hash,
                said.purpose, false, said.method, said.recorded_at, said.withdrawn_at)
            on conflict (id) do nothing;
    end loop;
end;
$$;

-- A network deletion erases by the table's own trigger. An account the restored database does not
-- have holds nothing to erase.
do $$
declare
    said record;
begin
    for said in
        select d.* from replay_deletions d
        join conv_accounts a on a.tenant_id = d.tenant_id and a.id = d.account_id
        order by d.subject, d.external_id
    loop
        perform set_config('kazsocial.tenant_id', said.tenant_id::text, true);
        perform kazsocial_note_deletion(
            said.tenant_id, said.account_id, said.external_id, said.subject, said.kind,
            said.network_at, said.platform_at);
        if said.lifted_at is not null then
            update conv_network_deletions set lifted_at = greatest(said.lifted_at, network_at)
                where tenant_id = said.tenant_id and account_id = said.account_id
                  and external_id = said.external_id and subject = said.subject
                  and lifted_at is null;
        end if;
    end loop;
end;
$$;

-- A forget the backup did not have. One already applied in the database in use was erased above;
-- one still waiting there stays unapplied, for the application to apply.
insert into forget_ledger
    (id, tenant_id, subject_kind, subject_hash, keys, forms, scope, person_id, reason, created_at, applied_at)
    select gen_random_uuid(), r.tenant_id, r.subject_kind, r.subject_hash, r.keys, r.forms,
        r.scope, r.person_id, r.reason, r.created_at, r.applied_at
    from replay_ledger r
    where exists (select 1 from tenants t where t.id = r.tenant_id)
    on conflict (tenant_id, subject_kind, subject_hash, scope) do update
        set keys = array(select distinct k from unnest(forget_ledger.keys || excluded.keys) as k),
            applied_at = excluded.applied_at
        where not (excluded.keys <@ forget_ledger.keys);
commit;
