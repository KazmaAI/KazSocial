-- 0060_keep_copy: one call gives a module's copies of message text their triggers.
--
-- A module's migration calls
--     select kazsocial_keep_copy('river_notes', array['body']);
-- on a table of its own that has tenant_id, account_id and external_id (the
-- message's id on the network). It installs what the network starter wrote by
-- hand: the copies are cleared when the message is deleted or its author is
-- erased, a late write is refused under an active tombstone, and the two take
-- one transaction lock, so they cannot pass each other. Everything is scoped to
-- the organisation and the account.

-- The same lock a module that writes these triggers by hand takes: tenant,
-- account, subject and external id, with lengths so no id can mimic another.
create function kazsocial_copy_lock(p_tenant uuid, p_account uuid, p_external text)
    returns void
    language plpgsql
    set search_path = public, pg_temp
    as $$
begin
    perform pg_advisory_xact_lock(hashtextextended(
        'kazsocial-content|'
        || length(p_tenant::text) || '|' || p_tenant::text || '|'
        || length(p_account::text) || '|' || p_account::text || '|'
        || length('content') || '|' || 'content' || '|'
        || length(p_external) || '|' || p_external, 0));
end;
$$;

-- A person's deletion names all their messages at once, too many to lock one by
-- one. It takes the account's lock alone; a write of words takes it shared.
create function kazsocial_copy_account_key(p_tenant uuid, p_account uuid)
    returns bigint
    language sql
    immutable
    set search_path = public, pg_temp
    as $$
    select hashtextextended(
        'kazsocial-copy-account|' || p_tenant::text || '|' || p_account::text, 0);
$$;

-- On conv_network_deletions. Arguments: the module's schema and table, then for
-- each column its name and the value that clears it, as an SQL expression.
create function kazsocial_copy_on_deletion()
    returns trigger
    language plpgsql
    set search_path = public, pg_temp
    as $$
declare
    changes text := '';
    stamped boolean;
    named text;
    at integer := 2;
begin
    -- A lift writes nothing back. A change of kind alone clears too.
    if NEW.lifted_at is not null then
        return NEW;
    end if;
    while at < TG_NARGS loop
        changes := changes || format('%I = %s, ', TG_ARGV[at], TG_ARGV[at + 1]);
        at := at + 2;
    end loop;
    changes := left(changes, -2);
    select exists (
        select 1 from pg_attribute
        where attrelid = format('%I.%I', TG_ARGV[0], TG_ARGV[1])::regclass
          and attname = 'cleared_at' and atttypid = 'timestamptz'::regtype
          and not attisdropped
    ) into stamped;
    if stamped then
        changes := changes || ', cleared_at = now()';
    end if;
    -- A content tombstone names one message. A person tombstone names the
    -- author of all their messages; a person and a post can share an id, so it
    -- is never read as a message's.
    if NEW.subject = 'content' then
        perform kazsocial_copy_lock(NEW.tenant_id, NEW.account_id, NEW.external_id);
        named := '= $3';
    else
        perform pg_advisory_xact_lock(
            kazsocial_copy_account_key(NEW.tenant_id, NEW.account_id));
        named := 'in (select i.external_id from conv_people p '
            'join conv_interactions i on i.tenant_id = p.tenant_id and i.person_id = p.id '
            'where p.tenant_id = $1 and p.account_id = $2 and p.external_user_id = $3 '
            'and i.account_id = $2)';
    end if;
    execute format(
        'update %I.%I set %s where tenant_id = $1 and account_id = $2 and external_id %s',
        TG_ARGV[0], TG_ARGV[1], changes, named)
        using NEW.tenant_id, NEW.account_id, NEW.external_id;
    return NEW;
end;
$$;

-- On the module's table. Arguments: for each column, a condition on $1 (the new
-- row) that is true when the column holds words.
create function kazsocial_copy_refuse()
    returns trigger
    language plpgsql
    set search_path = public, pg_temp
    as $$
declare
    holds boolean;
begin
    execute format('select coalesce(%s, false)', array_to_string(TG_ARGV, ' or '))
        into holds using NEW;
    if not holds then
        return NEW;
    end if;
    perform pg_advisory_xact_lock_shared(
        kazsocial_copy_account_key(NEW.tenant_id, NEW.account_id));
    perform kazsocial_copy_lock(NEW.tenant_id, NEW.account_id, NEW.external_id);
    -- Read after the lock: a deletion that held it has committed by now.
    if exists (
        select 1 from conv_network_deletions d
        where d.tenant_id = NEW.tenant_id
          and d.account_id = NEW.account_id
          and d.external_id = NEW.external_id
          and d.subject = 'content'
          and d.lifted_at is null
    ) or exists (
        select 1
        from conv_interactions i
        join conv_people p on p.tenant_id = i.tenant_id and p.id = i.person_id
        where i.tenant_id = NEW.tenant_id
          and i.account_id = NEW.account_id
          and i.external_id = NEW.external_id
          and i.deleted_on_network_at is not null
          and p.deleted_on_network_at is not null
    ) then
        raise exception 'active tombstone refuses text';
    end if;
    return NEW;
end;
$$;

create function kazsocial_keep_copy(p_table regclass, p_columns text[])
    returns void
    language plpgsql
    set search_path = public, pg_temp
    as $$
declare
    v_schema text;
    v_table text;
    v_trigger text;
    v_column text;
    v_type regtype;
    v_base pg_type;
    v_not_null boolean;
    v_generated boolean;
    v_empty text;
    v_holds text;
    on_deletion text;
    on_write text := '';
begin
    select n.nspname, c.relname into v_schema, v_table
        from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where c.oid = p_table;
    v_trigger := 'kazsocial_copy_' || v_table;
    if octet_length(v_trigger) > 63 then
        raise exception 'kazsocial_keep_copy: the table name % is too long', v_table;
    end if;
    if coalesce(cardinality(p_columns), 0) = 0 then
        raise exception 'kazsocial_keep_copy: name the columns of % that hold words', v_table;
    end if;
    if (select count(*) from pg_attribute a
        where a.attrelid = p_table and not a.attisdropped and a.attnotnull
          and (a.attname in ('tenant_id', 'account_id') and a.atttypid = 'uuid'::regtype
               or a.attname = 'external_id'
                  and a.atttypid in ('text'::regtype, 'varchar'::regtype))) <> 3 then
        raise exception 'kazsocial_keep_copy: % needs tenant_id uuid, account_id uuid and '
            'external_id text, each not null', v_table;
    end if;
    on_deletion := format('%L, %L', v_schema, v_table);
    foreach v_column in array p_columns loop
        select a.atttypid, a.attnotnull, a.attgenerated <> ''
            into v_type, v_not_null, v_generated
            from pg_attribute a
            where a.attrelid = p_table and a.attname = v_column
              and a.attnum > 0 and not a.attisdropped;
        if v_type is null then
            raise exception 'kazsocial_keep_copy: % has no column %', v_table, v_column;
        end if;
        if v_generated or v_column in ('tenant_id', 'account_id', 'external_id') then
            raise exception 'kazsocial_keep_copy: %.% is not a column to clear; name what '
                'holds the words', v_table, v_column;
        end if;
        select * into v_base from pg_type where oid = v_type;
        while v_base.typtype = 'd' loop
            v_not_null := v_not_null or v_base.typnotnull;
            select * into v_base from pg_type where oid = v_base.typbasetype;
        end loop;
        -- What holds nothing, for each kind of column that can hold words.
        if v_base.typcategory = 'A' then
            v_empty := '{}';
            v_holds := format('cardinality(($1).%I) > 0', v_column);
        elsif v_base.typname in ('json', 'jsonb') then
            v_empty := '{}';
            v_holds := format(
                '($1).%I::text not in (''{}'', ''[]'', ''""'', ''null'')', v_column);
        elsif v_base.typname = 'bytea' then
            v_empty := '';
            v_holds := format('octet_length(($1).%I) > 0', v_column);
        elsif v_base.typname in (
                'text', 'varchar', 'bpchar', 'citext', 'name', 'tsvector', 'hstore') then
            v_empty := '';
            v_holds := format('($1).%I::text <> ''''', v_column);
        elsif not v_not_null then
            v_empty := null;
            v_holds := format('($1).%I is not null', v_column);
        else
            raise exception 'kazsocial_keep_copy: %.% has no empty value; let it be null',
                v_table, v_column;
        end if;
        -- NULL where the column takes it: it never collides in a unique index.
        on_deletion := on_deletion || format(', %L, %L', v_column,
            case when v_not_null then format('%L', v_empty) else 'null' end);
        on_write := on_write || format('%s%L', case when on_write = '' then '' else ', ' end,
            v_holds);
    end loop;
    execute format(
        'create trigger %I after insert or update of kind, lifted_at on conv_network_deletions '
        'for each row execute function kazsocial_copy_on_deletion(%s)',
        v_trigger, on_deletion);
    execute format(
        'create trigger %I before insert or update on %I.%I '
        'for each row execute function kazsocial_copy_refuse(%s)',
        v_trigger, v_schema, v_table, on_write);
end;
$$;

-- Only a migration calls it. The runtime's role is taken off it again each time
-- it is prepared (composition.prepare_runtime_role).
revoke all on function kazsocial_keep_copy(regclass, text[]) from public;
