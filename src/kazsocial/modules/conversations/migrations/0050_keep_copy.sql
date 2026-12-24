-- 0050_keep_copy: one call gives a module's copies of message text their triggers.
--
-- A module's migration calls
--     select kazsocial_keep_copy('river_notes', array['body']);
-- on a table of its own that has tenant_id, account_id and external_id (the
-- message's id on the network). It installs what the network starter wrote by
-- hand, and clears the copies when the message's author is erased too: the
-- copies are cleared, and a late write is refused. A copy with words is taken
-- only for a message already stored, on an account that is not closed: without
-- the stored message no erasure would ever find the copy. Everything is scoped
-- to the organisation and the account.
--
-- The locks are those of 0049's order: the account's row for share, then the
-- message's id, then its author's id, as intake, deletion and erasure take
-- them. A writer and a deletion therefore cannot pass each other.

-- What a write of words holds. A module that changes a stored copy calls it
-- first, before the row is locked, in the same transaction.
create function kazsocial_copy_hold(p_tenant uuid, p_account uuid, p_external text)
    returns void
    language plpgsql
    set search_path = public, pg_temp
    as $$
declare
    author text;
begin
    -- For share: a close under way commits first, and is then seen.
    perform 1 from conv_accounts where tenant_id = p_tenant and id = p_account for share;
    perform kazsocial_hold_external(p_tenant, p_account, p_external);
    -- Read after that lock: the message may have just come in.
    select p.external_user_id into author
        from conv_interactions i
        join conv_people p on p.tenant_id = i.tenant_id and p.id = i.person_id
        where i.tenant_id = p_tenant and i.account_id = p_account
          and i.external_id = p_external;
    if author is not null then
        -- The key of a person's id that intake and erasure hold (store_sql).
        perform pg_advisory_xact_lock_shared(hashtextextended(
            'kazsocial-person:' || p_tenant || ':' || p_account || ':' || author, 0));
    end if;
end;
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
    -- The core holds the lock already; a tombstone written any other way
    -- takes it here.
    if NEW.subject = 'content' then
        perform kazsocial_hold_external(NEW.tenant_id, NEW.account_id, NEW.external_id);
        named := '= $3';
    else
        perform pg_advisory_xact_lock(hashtextextended(
            'kazsocial-person:' || NEW.tenant_id || ':' || NEW.account_id || ':'
            || NEW.external_id, 0));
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
    -- Another organisation's row, which row security refuses after this: the
    -- reads below would see nothing and hide that refusal.
    if row_security_active(TG_RELID)
        and NEW.tenant_id::text is distinct from current_setting('kazsocial.tenant_id', true)
    then
        return NEW;
    end if;
    perform kazsocial_copy_hold(NEW.tenant_id, NEW.account_id, NEW.external_id);
    -- Read after the locks: a deletion that held one has committed by now.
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
          and (
              i.deleted_on_network_at is not null and p.deleted_on_network_at is not null
              -- The author was erased since, or before this late message was
              -- written (0034): also when they came back as a new person.
              or exists (
                  select 1 from conv_network_deletions d
                  where d.tenant_id = i.tenant_id and d.account_id = i.account_id
                    and d.subject = 'person' and d.external_id = p.external_user_id
                    and (d.lifted_at is null
                         or d.kind = 'deleted' and i.occurred_at <= d.network_at)))
    ) then
        raise exception 'active tombstone refuses text';
    end if;
    if not exists (
        select 1 from conv_interactions i
        join conv_accounts a on a.tenant_id = i.tenant_id and a.id = i.account_id
        where i.tenant_id = NEW.tenant_id
          and i.account_id = NEW.account_id
          and i.external_id = NEW.external_id
          and a.withdrawn_at is null
    ) then
        raise exception 'no stored message of an open account takes this copy: store the '
            'message first';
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
        v_trigger := 'kazsocial_copy_' || md5(v_schema || '.' || v_table);
    end if;
    if coalesce(cardinality(p_columns), 0) = 0 then
        raise exception 'kazsocial_keep_copy: name the columns of % that hold words', v_table;
    end if;
    if cardinality(p_columns) <> (select count(distinct c) from unnest(p_columns) as c) then
        raise exception 'kazsocial_keep_copy: a column of % is named twice, or is null',
            v_table;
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
            -- Not "is not null": a composite with one empty field fails that.
            v_holds := format('($1).%I is distinct from null', v_column);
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
