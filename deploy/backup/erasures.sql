-- The list of what still exists, run on the database in use. A restore removes every row this
-- list does not name and empties every column it names as empty, so whatever any module erased
-- since the backup stays erased. It is built from the catalogue: a new table is listed without an
-- edit here. Ids, digests and short state words only, never anything a person wrote.
begin transaction isolation level repeatable read;
set local timezone = 'UTC';
create temp table listed (tab text, kind text, pk text, detail jsonb) on commit drop;

do $$
declare
    found_table record;
    keys text[];
    pk text;
begin
    -- An empty database would make a restore remove everything.
    if not exists (select 1 from public.tenants) then
        raise exception 'the database holds no organisation: no erasure list is written';
    end if;
    for found_table in
        select c.oid, c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind in ('r', 'p') and not c.relispartition
          and c.relname <> 'schema_migrations'
        order by c.relname
    loop
        select array_agg(a.attname::text order by array_position(i.indkey::int2[], a.attnum))
            into keys
            from pg_index i
            join pg_attribute a on a.attrelid = i.indrelid and a.attnum = any(i.indkey)
            where i.indrelid = found_table.oid and i.indisprimary;
        if keys is null then
            raise exception 'the table % has no primary key: a restore could not erase from it',
                found_table.relname;
        end if;
        select 'md5(jsonb_build_array(' || string_agg(format('t.%I', k), ', ') || ')::text)'
            into pk from unnest(keys) as k;
        insert into listed values (found_table.relname, 'table', '', to_jsonb(keys));
        execute format($list$
            insert into listed
            select %L, 'row', %s, coalesce(
                (select jsonb_object_agg(e.k, e.v) from jsonb_each(to_jsonb(t)) as e(k, v)
                 where e.v::text in ('null', '""', '{}', '[]', '"[removed]"', '"\\x"')
                    or jsonb_typeof(e.v) = 'boolean'
                    or (jsonb_typeof(e.v) = 'string' and e.k ~
                        '(withdrawn|closed|revoked|deleted|erased|removed|superseded|disabled|suspended|discarded|destroyed|disconnected)[a-z_]*_at$')
                    or (e.k in ('state', 'status') and e.v #>> '{}' ~ '^[a-z_]{1,40}$')),
                '{}'::jsonb)
            from public.%I as t
        $list$, found_table.relname, pk, found_table.relname);
    end loop;
end;
$$;

copy listed to stdout with (format csv);
commit;
