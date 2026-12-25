-- 0014_organisation: what an organisation uses to run itself.
--
-- Each change checks the member's right and writes its audit line in the same
-- transaction. The tenants table takes no write from the runtime's role
-- (storage 0003), so the functions that change it run as the owner and first
-- require the transaction to be bound to that organisation.

create function kazsocial_require_right(
    p_tenant uuid, p_member uuid, p_permission text, p_workspace uuid)
    returns void
    language plpgsql
    as $$
begin
    if not kazsocial_member_may(p_tenant, p_member, p_permission, p_workspace) then
        raise exception 'This member may not do that. لا يحق لهذا العضو ذلك.'
            using errcode = 'insufficient_privilege', detail = p_permission;
    end if;
end;
$$;

-- One audit line for a change another module stores itself.
create function kazsocial_note_action(
    p_tenant uuid, p_actor uuid, p_permission text, p_workspace uuid,
    p_action text, p_target_type text, p_target_id text, p_trace text)
    returns void
    language plpgsql
    as $$
begin
    perform kazsocial_require_right(p_tenant, p_actor, p_permission, p_workspace);
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, p_workspace, p_action, p_target_type, p_target_id,
        '{}'::jsonb, p_trace);
end;
$$;

create function kazsocial_set_workspace_archived(
    p_tenant uuid, p_actor uuid, p_workspace uuid, p_archived boolean, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_status text;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_right(p_tenant, p_actor, 'workspace.manage', p_workspace);
    select status into v_status from workspaces
        where tenant_id = p_tenant and id = p_workspace for update;
    -- A suspended workspace is left as it is: restoring is not a way around that.
    if v_status is null
       or v_status is distinct from (case when p_archived then 'active' else 'archived' end) then
        raise exception 'No such workspace to change. لا توجد مساحة عمل لتغييرها.'
            using errcode = 'KZ002';
    end if;
    update workspaces
        set status = case when p_archived then 'archived' else 'active' end,
            archived_at = case when p_archived then now() end
        where tenant_id = p_tenant and id = p_workspace;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, p_workspace,
        case when p_archived then 'workspace.archived' else 'workspace.restored' end,
        'workspace', p_workspace::text, '{}'::jsonb, p_trace);
end;
$$;

-- Every row that names one workspace, table by table, read from the foreign
-- keys, so a table added later is counted too. "goes" is removed with it;
-- "blocks" stops the delete: a key that refuses it, or a row that holds a
-- secret its own module must take back first. A row a key would set to null
-- goes too, so nothing of a workspace becomes the whole organisation's.
create function kazsocial_workspace_rows(p_tenant uuid, p_workspace uuid)
    returns table (part regclass, via name, amount bigint, blocks boolean, nulls boolean)
    language plpgsql
    as $$
declare
    r record;
    v_amount bigint;
begin
    for r in
        select c.conrelid::regclass as rel, c.confdeltype as kind, a.attname as col,
               exists (select 1 from pg_constraint s
                       where s.contype = 'f' and s.conrelid = c.conrelid
                         and s.confrelid = to_regclass('secret_refs')) as holds_secret
        from pg_constraint c
        cross join lateral unnest(c.conkey, c.confkey) as k(own, ref)
        join pg_attribute a on a.attrelid = c.conrelid and a.attnum = k.own
        join pg_attribute f on f.attrelid = c.confrelid and f.attnum = k.ref
        where c.contype = 'f' and c.confrelid = 'workspaces'::regclass
          and f.attname = 'id' and c.conparentid = 0
    loop
        execute format('select count(*) from %s where tenant_id = $1 and %I = $2', r.rel, r.col)
            into v_amount using p_tenant, p_workspace;
        if v_amount > 0 then
            part := r.rel;
            via := r.col;
            amount := v_amount;
            blocks := r.kind in ('a', 'r') or (r.kind <> 'c' and r.holds_secret);
            nulls := r.kind in ('n', 'd');
            return next;
        end if;
    end loop;
end;
$$;

create function kazsocial_workspace_contents(p_tenant uuid, p_actor uuid, p_workspace uuid)
    returns table (part text, amount bigint, blocks boolean)
    language plpgsql
    as $$
begin
    perform kazsocial_require_right(p_tenant, p_actor, 'workspace.delete', p_workspace);
    return query
        select w.part::text, w.amount, w.blocks
        from kazsocial_workspace_rows(p_tenant, p_workspace) w order by 1;
end;
$$;

create function kazsocial_delete_workspace(
    p_tenant uuid, p_actor uuid, p_workspace uuid, p_name text, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_row workspaces%rowtype;
    v_gone jsonb;
    r record;
    v_left boolean;
    v_progress boolean;
    v_count bigint;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_right(p_tenant, p_actor, 'workspace.delete', p_workspace);
    select * into v_row from workspaces
        where tenant_id = p_tenant and id = p_workspace for update;
    if not found or v_row.status <> 'archived' then
        raise exception 'Only an archived workspace is deleted. لا تُحذف إلا مساحة عمل مؤرشفة.'
            using errcode = 'KZ002';
    end if;
    if p_name is distinct from v_row.name_en and p_name is distinct from v_row.name_ar then
        raise exception 'The name does not match. الاسم غير مطابق.' using errcode = 'KZ007';
    end if;
    if exists (select 1 from kazsocial_workspace_rows(p_tenant, p_workspace) w where w.blocks) then
        raise exception 'The workspace still holds things. ما زالت في المساحة أشياء.'
            using errcode = 'KZ008';
    end if;
    select coalesce(jsonb_object_agg(w.part::text || '.' || w.via, w.amount), '{}'::jsonb)
        into v_gone from kazsocial_workspace_rows(p_tenant, p_workspace) w;
    -- Rows a key would set to null go first. One may wait for another.
    loop
        v_left := false;
        v_progress := false;
        for r in
            select * from kazsocial_workspace_rows(p_tenant, p_workspace) w where w.nulls
        loop
            begin
                execute format('delete from %s where tenant_id = $1 and %I = $2', r.part, r.via)
                    using p_tenant, p_workspace;
                get diagnostics v_count = row_count;
                v_progress := v_progress or v_count > 0;
            exception when integrity_constraint_violation then
                v_left := true;
            end;
        end loop;
        exit when not v_left;
        if not v_progress then
            raise exception 'The workspace still holds things. ما زالت في المساحة أشياء.'
                using errcode = 'KZ008';
        end if;
    end loop;
    delete from member_roles
        where tenant_id = p_tenant and scope_kind = 'workspace' and scope_id = p_workspace;
    delete from workspaces where tenant_id = p_tenant and id = p_workspace;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, p_workspace, 'workspace.deleted', 'workspace',
        p_workspace::text, jsonb_build_object('removed', v_gone), p_trace);
end;
$$;

create function kazsocial_read_settings(p_tenant uuid, p_actor uuid, p_workspace uuid)
    returns table (key text, value text)
    language plpgsql
    as $$
#variable_conflict use_column
begin
    perform kazsocial_require_right(p_tenant, p_actor, 'settings.view', p_workspace);
    if p_workspace is null then
        return query select s.key, s.value::text from tenant_settings s
            where s.tenant_id = p_tenant;
    else
        return query select s.key, s.value::text from workspace_settings s
            where s.tenant_id = p_tenant and s.workspace_id = p_workspace;
    end if;
end;
$$;

create function kazsocial_change_workspace_setting(
    p_tenant uuid, p_member uuid, p_workspace uuid, p_key text, p_value jsonb, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_old jsonb;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_right(p_tenant, p_member, 'settings.manage', p_workspace);
    -- An archived workspace is read-only.
    if not exists (select 1 from workspaces
                   where tenant_id = p_tenant and id = p_workspace and status = 'active') then
        raise exception 'No such active workspace. لا توجد مساحة عمل نشطة بهذا.'
            using errcode = 'KZ002';
    end if;
    select value into v_old from workspace_settings
        where tenant_id = p_tenant and workspace_id = p_workspace and key = p_key for update;
    insert into workspace_settings (id, tenant_id, workspace_id, key, value, updated_by)
    values (gen_random_uuid(), p_tenant, p_workspace, p_key, p_value, p_member)
    on conflict (tenant_id, workspace_id, key) do update
        set value = excluded.value, updated_by = excluded.updated_by,
            version = workspace_settings.version + 1;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_member, p_workspace, 'settings.changed', 'setting', p_key,
        jsonb_build_object('old', v_old, 'new', p_value), p_trace);
end;
$$;

create function kazsocial_save_preferences(
    p_tenant uuid, p_member uuid, p_locale text, p_timezone text, p_trace text)
    returns void
    language plpgsql
    as $$
begin
    if not kazsocial_member_active(p_tenant, p_member) then
        raise exception 'This member may not do that. لا يحق لهذا العضو ذلك.'
            using errcode = 'insufficient_privilege', detail = 'member.active';
    end if;
    insert into member_preferences (id, tenant_id, member_id, locale, timezone)
    values (gen_random_uuid(), p_tenant, p_member, p_locale, p_timezone)
    on conflict (tenant_id, member_id) do update
        set locale = excluded.locale, timezone = excluded.timezone, updated_at = now();
    perform kazsocial_audit_append(
        p_tenant, 'member', p_member, null, 'preferences.changed', 'member', p_member::text,
        '{}'::jsonb, p_trace);
end;
$$;

create function kazsocial_transfer_ownership(
    p_tenant uuid, p_actor uuid, p_to uuid, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_owner uuid;
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'tenant.transfer');
    select id into v_owner from roles where tenant_id = p_tenant and key = 'owner' and builtin;
    if not exists (select 1 from member_roles
                   where tenant_id = p_tenant and member_id = p_actor and role_id = v_owner
                     and principal_kind = 'member' and scope_kind = 'tenant') then
        raise exception 'Only an owner gives ownership. لا ينقل الملكية إلا مالك.'
            using errcode = 'insufficient_privilege', detail = 'tenant.transfer';
    end if;
    if p_to = p_actor or not exists (
            select 1 from members where tenant_id = p_tenant and id = p_to and status = 'active') then
        raise exception 'No such other active member. لا يوجد عضو نشط آخر بهذا.'
            using errcode = 'KZ002';
    end if;
    insert into member_roles (id, tenant_id, member_id, role_id, scope_kind, granted_by)
    values (gen_random_uuid(), p_tenant, p_to, v_owner, 'tenant', p_actor)
    on conflict do nothing;
    -- A grant already there with an end date is made lasting.
    update member_roles set expires_at = null
        where tenant_id = p_tenant and member_id = p_to and role_id = v_owner
          and principal_kind = 'member' and scope_kind = 'tenant';
    delete from member_roles
        where tenant_id = p_tenant and member_id = p_actor and role_id = v_owner
          and principal_kind = 'member' and scope_kind = 'tenant';
    perform kazsocial_keep_an_administrator(p_tenant);
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'tenant.ownership_transferred', 'member', p_to::text,
        '{}'::jsonb, p_trace);
end;
$$;

create function kazsocial_require_bound_tenant(p_tenant uuid)
    returns void
    language plpgsql
    as $$
begin
    if p_tenant is distinct from
       nullif(current_setting('kazsocial.tenant_id', true), '')::uuid then
        raise exception 'Only your own organisation. جهتك وحدها.'
            using errcode = 'insufficient_privilege', detail = 'tenant.manage';
    end if;
end;
$$;

-- A null leaves the stored value.
create function kazsocial_update_tenant(
    p_tenant uuid, p_actor uuid, p_name_en text, p_name_ar text, p_locale text,
    p_timezone text, p_trace text)
    returns void
    language plpgsql
    security definer
    set search_path from current
    as $$
begin
    perform kazsocial_require_bound_tenant(p_tenant);
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'tenant.manage');
    update tenants set
        name_en = coalesce(p_name_en, name_en), name_ar = coalesce(p_name_ar, name_ar),
        default_locale = coalesce(p_locale, default_locale),
        timezone = coalesce(p_timezone, timezone)
        where id = p_tenant;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'tenant.updated', 'tenant', p_tenant::text,
        '{}'::jsonb, p_trace);
end;
$$;

-- A scheduled deletion is its due time on the tenants row. The organisation
-- stays active while it waits: its members could not sign in to cancel otherwise.
alter table tenants add column delete_after timestamptz;

create function kazsocial_schedule_deletion(
    p_tenant uuid, p_actor uuid, p_due timestamptz, p_trace text)
    returns void
    language plpgsql
    security definer
    set search_path from current
    as $$
begin
    perform kazsocial_require_bound_tenant(p_tenant);
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'tenant.delete');
    if p_due is null or p_due < now() + interval '30 days' then
        raise exception 'A deletion waits at least 30 days. ينتظر الحذف 30 يومًا على الأقل.'
            using errcode = 'invalid_parameter_value';
    end if;
    update tenants set delete_after = p_due where id = p_tenant and delete_after is null;
    if not found then
        raise exception 'A deletion is already waiting. يوجد حذف مجدول بالفعل.'
            using errcode = 'KZ003';
    end if;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'tenant.deletion_scheduled', 'tenant',
        p_tenant::text, jsonb_build_object('due_at', p_due), p_trace);
end;
$$;

create function kazsocial_cancel_deletion(p_tenant uuid, p_actor uuid, p_trace text)
    returns void
    language plpgsql
    security definer
    set search_path from current
    as $$
begin
    perform kazsocial_require_bound_tenant(p_tenant);
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'tenant.delete');
    update tenants set delete_after = null
        where id = p_tenant and status = 'active' and delete_after is not null;
    if not found then
        raise exception 'No deletion is waiting. لا يوجد حذف مجدول.' using errcode = 'KZ010';
    end if;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'tenant.deletion_cancelled', 'tenant',
        p_tenant::text, '{}'::jsonb, p_trace);
end;
$$;

-- The point of no return, by the database's owner: due, and no legal hold.
-- From here the organisation is 'deleted' and cannot be cancelled. It may be
-- called again to finish a purge that stopped.
create function kazsocial_begin_purge(p_tenant uuid, p_objects boolean, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_status text;
    v_due timestamptz;
begin
    perform kazsocial_require_database_owner();
    perform kazsocial_access_lock(p_tenant);
    select status, delete_after into v_status, v_due
        from kazsocial_locked_tenant(p_tenant);
    -- A suspended organisation is not purged: its members cannot cancel.
    if v_status is distinct from 'deleted'
       and (v_status is distinct from 'active' or v_due is null or v_due > now()) then
        raise exception 'No deletion is due. لا يوجد حذف حان موعده.' using errcode = 'KZ010';
    end if;
    -- A legal hold refuses this change (privacy's trigger on tenants).
    update tenants set status = 'deleted', deleted_at = now() where id = p_tenant;
    -- With no object store to empty, stored files would be left behind.
    if not p_objects and kazsocial_tenant_has_files(p_tenant) then
        raise exception 'No object store to empty. لا يوجد مخزن ملفات لإفراغه.'
            using errcode = 'KZ008';
    end if;
    perform kazsocial_audit_append(
        p_tenant, 'system', null, null, 'tenant.purge_begun', 'tenant', p_tenant::text,
        '{}'::jsonb, p_trace);
end;
$$;

-- Every row of the organisation in every table with a tenant_id. The audit log
-- is append-only and stays, with the tenants row it names, emptied of names.
-- A person who belonged only here is removed from users. One transaction.
--
-- Modules' own guards keep a row while the organisation lives: an approval's
-- decision, a behaviour version, a released hold, a module another one needs.
-- Their triggers on an update or a delete are off while the rows go, by the
-- owner and in this transaction only; a failure turns them on again. Until it
-- commits, other organisations' writes to those tables wait.
create function kazsocial_purge_tenant(p_tenant uuid, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_users uuid[];
    v_user uuid;
    r record;
    v_left boolean;
    v_progress boolean;
    v_count bigint;
    v_pass integer := 0;
    v_guards text[];
    v_guard text;
begin
    -- One purge at a time for the whole installation. Disabling a trigger
    -- takes ShareRowExclusiveLock until this transaction ends, and the trigger
    -- list has no order, so two purges lock the same tables in different
    -- orders and wait on each other. This lock is taken before
    -- kazsocial_access_lock, kazsocial_locked_tenant and every table lock.
    -- Nothing else takes it, and kazsocial_begin_purge does not, so a purge
    -- never holds a lock those take while it waits for one they hold. The key
    -- is the hash of this fixed string. It is not kazsocial.access, nor any
    -- other advisory key.
    perform pg_advisory_xact_lock(hashtextextended('kazsocial.purge', 0));
    perform kazsocial_require_database_owner();
    perform kazsocial_access_lock(p_tenant);
    if (kazsocial_locked_tenant(p_tenant)).status is distinct from 'deleted' then
        raise exception 'No deletion is waiting. لا يوجد حذف مجدول.' using errcode = 'KZ010';
    end if;
    -- Nothing changes here. It asks every guard on a deleted organisation before
    -- any row goes, the holds themselves among them.
    update tenants set deleted_at = deleted_at where id = p_tenant;
    select coalesce(array_agg(user_id), '{}') into v_users
        from members where tenant_id = p_tenant;
    select coalesce(array_agg(format('%s|%I', t.tgrelid::regclass, t.tgname)), '{}')
        into v_guards
        from pg_trigger t
        join pg_class c on c.oid = t.tgrelid
        join pg_attribute a on a.attrelid = c.oid and a.attname = 'tenant_id'
            and not a.attisdropped
        -- tgtype: 8 is delete, 16 is update (a key that sets a column null).
        where not t.tgisinternal and t.tgparentid = 0 and t.tgenabled = 'O'
          and t.tgtype & 24 <> 0
          and c.relnamespace = (select relnamespace from pg_class
                                where oid = 'tenants'::regclass)
          and c.oid <> 'audit_log'::regclass;
    foreach v_guard in array v_guards loop
        execute format('alter table %s disable trigger %s',
                       split_part(v_guard, '|', 1), split_part(v_guard, '|', 2));
    end loop;
    -- Asked again: legal_holds is locked now, so no new hold can slip in.
    update tenants set deleted_at = deleted_at where id = p_tenant;
    loop
        v_left := false;
        v_progress := false;
        for r in
            select c.oid::regclass as rel
            from pg_class c
            join pg_attribute a on a.attrelid = c.oid and a.attname = 'tenant_id'
                and not a.attisdropped
            where c.relkind in ('r', 'p') and not c.relispartition
              and c.relnamespace = (select relnamespace from pg_class
                                    where oid = 'tenants'::regclass)
              and c.oid <> 'audit_log'::regclass
        loop
            begin
                execute format('delete from %s where tenant_id = $1', r.rel) using p_tenant;
                get diagnostics v_count = row_count;
                v_progress := v_progress or v_count > 0;
            exception when integrity_constraint_violation then
                v_left := true;
            end;
        end loop;
        exit when not v_left and not v_progress;
        v_pass := v_pass + 1;
        if not v_progress or v_pass > 100 then
            raise exception 'Some rows could not be removed. تعذرت إزالة بعض الصفوف.'
                using errcode = 'KZ008';
        end if;
    end loop;
    -- A table with a deferred check still waiting cannot be altered.
    set constraints all immediate;
    foreach v_guard in array v_guards loop
        execute format('alter table %s enable trigger %s',
                       split_part(v_guard, '|', 1), split_part(v_guard, '|', 2));
    end loop;
    foreach v_user in array v_users loop
        begin
            delete from users where id = v_user and not platform_operator;
        exception when integrity_constraint_violation then
            null; -- another organisation still has this person
        end;
    end loop;
    update tenants set
        name_en = 'Deleted organisation', name_ar = 'جهة محذوفة',
        slug = 'deleted-' || replace(id::text, '-', ''), law_profile = null
        where id = p_tenant;
    perform kazsocial_audit_append(
        p_tenant, 'system', null, null, 'tenant.purged', 'tenant', p_tenant::text,
        '{}'::jsonb, p_trace);
end;
$$;
