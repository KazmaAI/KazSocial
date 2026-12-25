-- 0002_sign_in: passwords, one-time tokens, second factors, sessions and keys.
--
-- The runtime's role holds no right on users, user_credentials and
-- user_sessions. It reaches them through the functions here, which run as the
-- owner and take or return one person's rows, or one row by the digest of a
-- secret. None of them lists people.
--
-- Errors as in 0005_membership of tenancy.

-- Failures of one account since failed_since. users.locked_until is the lock.
alter table users
    add column failed_sign_ins integer not null default 0,
    add column failed_since timestamptz;

-- 'token': a one-time token or code; label holds its purpose.
alter table user_credentials drop constraint user_credentials_kind_check;
alter table user_credentials add constraint user_credentials_kind_check
    check (kind in ('password', 'totp', 'webauthn', 'recovery_codes', 'token'));
alter table user_credentials
    add column expires_at timestamptz,
    add column attempts integer not null default 0;
create index user_credentials_verifier_idx on user_credentials (kind, verifier);

-- The quiet end moves by this many minutes at each use.
alter table user_sessions add column idle_minutes integer not null default 30;

-- TOTP seeds belong to no organisation: the vault seals them under this one.
insert into tenants (id, slug, name_en, name_ar, kind)
    values ('00000000-0000-7000-8000-000000000001', 'platform', 'Platform', 'المنصة', 'platform')
    on conflict do nothing;

-- people ---------------------------------------------------------------------

-- A null leaves the field. An address is only ever marked proved, never unproved.
create function kazsocial_update_user(p_user uuid, p_name text, p_locale text, p_verified boolean)
    returns void
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    update users
        set display_name = coalesce(p_name, display_name),
            locale = coalesce(p_locale, locale),
            email_verified_at = case
                when p_verified then coalesce(email_verified_at, now())
                else email_verified_at end
        where id = p_user;
    if not found then
        raise exception 'No such person. لا يوجد هذا الشخص.' using errcode = 'KZ002';
    end if;
end;
$$;

-- members has forced row security, so each organisation is bound in turn.
create function kazsocial_user_organisations(p_user uuid)
    returns setof uuid
    language plpgsql security definer set search_path = public, pg_temp
    as $$
declare
    v_before text := coalesce(current_setting('kazsocial.tenant_id', true), '');
    v_tenant uuid;
begin
    for v_tenant in select id from tenants where status = 'active' order by id loop
        perform set_config('kazsocial.tenant_id', v_tenant::text, true);
        if exists (select 1 from members
                   where tenant_id = v_tenant and user_id = p_user and status = 'active') then
            return next v_tenant;
        end if;
    end loop;
    perform set_config('kazsocial.tenant_id', v_before, true);
end;
$$;

create function kazsocial_note_sign_in(p_user uuid, p_ok boolean, p_limit integer, p_minutes integer)
    returns void
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    if p_ok then
        update users
            set failed_sign_ins = 0, failed_since = null, locked_until = null,
                last_sign_in_at = now()
            where id = p_user;
        return;
    end if;
    -- One statement, so attempts at the same moment are each counted.
    update users
        set failed_sign_ins = case
                when failed_since is null or failed_since < now() - make_interval(mins => p_minutes)
                then 1 else failed_sign_ins + 1 end,
            failed_since = case
                when failed_since is null or failed_since < now() - make_interval(mins => p_minutes)
                then now() else failed_since end
        where id = p_user;
    update users set locked_until = now() + make_interval(mins => p_minutes)
        where id = p_user and failed_sign_ins >= p_limit;
end;
$$;

create function kazsocial_failed_sign_ins(p_user uuid, p_since timestamptz)
    returns integer
    language sql stable security definer set search_path = public, pg_temp
    as $$
    select coalesce(
        (select failed_sign_ins from users where id = p_user and failed_since >= p_since), 0);
$$;

-- passwords ------------------------------------------------------------------

-- The current one has disabled_at null. Older ones are kept to refuse reuse.
create function kazsocial_passwords(p_user uuid, p_count integer)
    returns table (verifier text, is_current boolean, set_at timestamptz)
    language sql stable security definer set search_path = public, pg_temp
    as $$
    select c.verifier, c.disabled_at is null, c.created_at
    from user_credentials c
    where c.user_id = p_user and c.kind = 'password'
    order by c.created_at desc, c.id desc limit greatest(p_count, 0);
$$;

-- A new password ends every session and every unused token of the person.
create function kazsocial_set_password(p_id uuid, p_user uuid, p_verifier text, p_keep integer)
    returns void
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    perform 1 from users where id = p_user and status = 'active' for update;
    if not found then
        raise exception 'That person cannot be used. لا يمكن استخدام هذا الشخص.'
            using errcode = 'KZ002';
    end if;
    update user_credentials set disabled_at = now()
        where user_id = p_user and kind = 'password' and disabled_at is null;
    insert into user_credentials (id, user_id, kind, verifier, created_at)
        values (p_id, p_user, 'password', p_verifier, clock_timestamp());
    delete from user_credentials where id in (
        select id from user_credentials where user_id = p_user and kind = 'password'
        order by created_at desc, id desc offset greatest(p_keep, 1));
    delete from user_credentials where user_id = p_user and kind = 'token';
    update user_sessions set revoked_at = now() where user_id = p_user and revoked_at is null;
    update users set failed_sign_ins = 0, failed_since = null, locked_until = null
        where id = p_user;
end;
$$;

-- The same password under stronger parameters. Ends nothing. Does nothing when
-- the password changed in between.
create function kazsocial_renew_password(p_user uuid, p_old text, p_new text)
    returns void
    language sql security definer set search_path = public, pg_temp
    as $$
    update user_credentials set verifier = p_new
    where user_id = p_user and kind = 'password' and disabled_at is null and verifier = p_old;
$$;

create function kazsocial_remove_password(p_user uuid)
    returns void
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    delete from user_credentials where user_id = p_user and kind = 'password';
    update user_sessions set revoked_at = now() where user_id = p_user and revoked_at is null;
end;
$$;

-- one-time tokens and codes --------------------------------------------------

create function kazsocial_issue_token(
    p_id uuid, p_user uuid, p_purpose text, p_verifier text, p_seconds integer)
    returns void
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    delete from user_credentials
        where user_id = p_user and kind = 'token' and expires_at <= now();
    insert into user_credentials (id, user_id, kind, label, verifier, expires_at)
        values (p_id, p_user, 'token', p_purpose, p_verifier,
                now() + make_interval(secs => p_seconds));
end;
$$;

-- The delete is the spending, so of two at the same moment one gets the person.
create function kazsocial_redeem_token(p_purpose text, p_verifier text)
    returns uuid
    language sql security definer set search_path = public, pg_temp
    as $$
    delete from user_credentials
    where kind = 'token' and label = p_purpose and verifier = p_verifier and expires_at > now()
    returning user_id;
$$;

-- Counts the attempt before the code is compared.
create function kazsocial_try_code(p_id uuid, p_limit integer)
    returns text
    language sql security definer set search_path = public, pg_temp
    as $$
    update user_credentials set attempts = attempts + 1
    where id = p_id and kind = 'token' and expires_at > now() and attempts < p_limit
    returning verifier;
$$;

create function kazsocial_spend_code(p_id uuid)
    returns uuid
    language sql security definer set search_path = public, pg_temp
    as $$
    delete from user_credentials where id = p_id and kind = 'token' returning user_id;
$$;

create function kazsocial_revoke_tokens(p_user uuid, p_purpose text)
    returns integer
    language plpgsql security definer set search_path = public, pg_temp
    as $$
declare
    v_count integer;
begin
    delete from user_credentials
        where user_id = p_user and kind = 'token' and label = p_purpose and expires_at > now();
    get diagnostics v_count = row_count;
    return v_count;
end;
$$;

-- second factors -------------------------------------------------------------

create function kazsocial_replace_recovery_codes(p_user uuid, p_verifiers text[])
    returns void
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    perform 1 from users where id = p_user for update;
    delete from user_credentials where user_id = p_user and kind = 'recovery_codes';
    insert into user_credentials (id, user_id, kind, verifier)
        select gen_random_uuid(), p_user, 'recovery_codes', item
        from unnest(p_verifiers) as item;
end;
$$;

create function kazsocial_redeem_recovery_code(p_user uuid, p_verifier text)
    returns boolean
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    delete from user_credentials
        where user_id = p_user and kind = 'recovery_codes' and verifier = p_verifier;
    return found;
end;
$$;

create function kazsocial_recovery_codes_left(p_user uuid)
    returns integer
    language sql stable security definer set search_path = public, pg_temp
    as $$
    select count(*)::integer from user_credentials
    where user_id = p_user and kind = 'recovery_codes';
$$;

-- label 'pending' until a code confirms it. sign_count is the last step used.
create function kazsocial_begin_totp(p_id uuid, p_user uuid, p_sealed text)
    returns void
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    delete from user_credentials
        where user_id = p_user and kind = 'totp' and label = 'pending';
    insert into user_credentials (id, user_id, kind, label, verifier)
        values (p_id, p_user, 'totp', 'pending', p_sealed);
end;
$$;

create function kazsocial_totp(p_user uuid, p_pending boolean)
    returns table (id uuid, sealed text, created_at timestamptz)
    language sql stable security definer set search_path = public, pg_temp
    as $$
    select c.id, c.verifier, c.created_at from user_credentials c
    where c.user_id = p_user and c.kind = 'totp'
      and (c.label is not distinct from 'pending') = p_pending;
$$;

-- False when this step, or a later one, was already used.
create function kazsocial_use_totp_step(p_id uuid, p_step bigint)
    returns boolean
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    update user_credentials set sign_count = p_step, last_used_at = now()
        where id = p_id and kind = 'totp' and coalesce(sign_count, 0) < p_step;
    return found;
end;
$$;

create function kazsocial_confirm_totp(p_user uuid, p_id uuid, p_step bigint)
    returns boolean
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    perform 1 from users where id = p_user for update;
    if not exists (select 1 from user_credentials
                   where id = p_id and user_id = p_user and kind = 'totp' and label = 'pending') then
        return false;
    end if;
    delete from user_credentials where user_id = p_user and kind = 'totp' and id <> p_id;
    update user_credentials set label = null, sign_count = p_step where id = p_id;
    return true;
end;
$$;

create function kazsocial_remove_totp(p_user uuid)
    returns void
    language sql security definer set search_path = public, pg_temp
    as $$
    delete from user_credentials where user_id = p_user and kind = 'totp';
$$;

-- sessions -------------------------------------------------------------------

-- Whether the person is an active member of an active organisation. Binds it.
create function kazsocial_is_active_member(p_tenant uuid, p_user uuid)
    returns boolean
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    perform kazsocial_bind_organisation(p_tenant);
    return kazsocial_tenant_active(p_tenant) and exists (
        select 1 from members
        where tenant_id = p_tenant and user_id = p_user and status = 'active');
end;
$$;

create function kazsocial_create_session(
    p_id uuid, p_user uuid, p_hash bytea, p_tenant uuid, p_method text, p_device uuid,
    p_ip inet, p_agent text, p_second boolean, p_idle integer, p_hours integer, p_max integer)
    returns timestamptz
    language plpgsql security definer set search_path = public, pg_temp
    as $$
declare
    v_expires timestamptz := now() + make_interval(hours => p_hours);
begin
    perform 1 from users where id = p_user and status = 'active' for update;
    if not found or (p_tenant is not null and not kazsocial_is_active_member(p_tenant, p_user)) then
        raise exception 'This person may not sign in there. لا يحق لهذا الشخص الدخول هناك.'
            using errcode = 'insufficient_privilege', detail = 'identity.session';
    end if;
    -- The newest p_max - 1 live ones stay beside this one.
    update user_sessions set revoked_at = now() where id in (
        select id from user_sessions
        where user_id = p_user and revoked_at is null and expires_at > now()
          and idle_expires_at > now()
        order by created_at desc, id desc offset greatest(p_max - 1, 0));
    insert into user_sessions (
        id, user_id, token_hash, active_tenant, method, device_id, ip, user_agent, mfa_at,
        expires_at, idle_minutes, idle_expires_at, last_seen_at)
    values (
        p_id, p_user, p_hash, p_tenant, p_method, p_device, p_ip, p_agent,
        case when p_second then now() end, v_expires, p_idle,
        least(v_expires, now() + make_interval(mins => p_idle)), now());
    return v_expires;
end;
$$;

-- The live session of a token's digest, and its quiet end moves.
create function kazsocial_resolve_session(p_hash bytea)
    returns setof user_sessions
    language plpgsql security definer set search_path = public, pg_temp
    as $$
declare
    v_session user_sessions%rowtype;
begin
    select s.* into v_session from user_sessions s
        join users u on u.id = s.user_id and u.status = 'active'
        where s.token_hash = p_hash and s.revoked_at is null
          and s.expires_at > now() and s.idle_expires_at > now();
    if not found or (v_session.active_tenant is not null
            and not kazsocial_is_active_member(v_session.active_tenant, v_session.user_id)) then
        return;
    end if;
    return query
        update user_sessions
            set last_seen_at = now(),
                idle_expires_at = least(expires_at, now() + make_interval(mins => idle_minutes))
            where id = v_session.id and revoked_at is null
            returning *;
end;
$$;

-- A new secret and an organisation for a live session. Both ends stay, the
-- quiet one no later than the organisation's own.
create function kazsocial_bind_session(
    p_id uuid, p_hash bytea, p_tenant uuid, p_idle integer, p_hours integer)
    returns timestamptz
    language plpgsql security definer set search_path = public, pg_temp
    as $$
declare
    v_session user_sessions%rowtype;
    v_expires timestamptz;
begin
    select * into v_session from user_sessions
        where id = p_id and revoked_at is null and expires_at > now() and idle_expires_at > now()
        for update;
    if not found or not kazsocial_is_active_member(p_tenant, v_session.user_id) then
        raise exception 'This session may not go there. لا يحق لهذه الجلسة ذلك.'
            using errcode = 'insufficient_privilege', detail = 'identity.session';
    end if;
    v_expires := least(v_session.expires_at, v_session.created_at + make_interval(hours => p_hours));
    update user_sessions
        set token_hash = p_hash, active_tenant = p_tenant, expires_at = v_expires,
            idle_minutes = p_idle,
            idle_expires_at = least(v_expires, now() + make_interval(mins => p_idle))
        where id = p_id;
    return v_expires;
end;
$$;

create function kazsocial_end_session(p_hash bytea)
    returns void
    language sql security definer set search_path = public, pg_temp
    as $$
    update user_sessions set revoked_at = now() where token_hash = p_hash and revoked_at is null;
$$;

-- An organisation sees and ends only sessions bound to it: a person's own, or
-- anyone's for a member who holds member.manage.
create function kazsocial_require_session_owner(p_tenant uuid, p_actor uuid, p_user uuid)
    returns void
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    perform kazsocial_bind_organisation(p_tenant);
    if current_setting('kazsocial.tenant_id')::uuid <> p_tenant
       or not (
           kazsocial_member_may(p_tenant, p_actor, 'member.manage')
           or (kazsocial_member_active(p_tenant, p_actor) and exists (
               select 1 from members
               where tenant_id = p_tenant and id = p_actor and user_id = p_user))) then
        raise exception 'This member may not do that. لا يحق لهذا العضو ذلك.'
            using errcode = 'insufficient_privilege', detail = 'member.manage';
    end if;
end;
$$;

create function kazsocial_list_sessions(p_tenant uuid, p_actor uuid, p_user uuid)
    returns setof user_sessions
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    perform kazsocial_require_session_owner(p_tenant, p_actor, p_user);
    return query select * from user_sessions
        where user_id = p_user and active_tenant = p_tenant and revoked_at is null
          and expires_at > now() and idle_expires_at > now()
        order by created_at desc, id;
end;
$$;

create function kazsocial_revoke_sessions(
    p_tenant uuid, p_actor uuid, p_user uuid, p_session uuid, p_keep uuid, p_trace text)
    returns integer
    language plpgsql security definer set search_path = public, pg_temp
    as $$
declare
    v_user uuid := p_user;
    v_count integer;
begin
    if v_user is null then
        select user_id into v_user from user_sessions
            where id = p_session and active_tenant = p_tenant;
        if v_user is null then
            raise exception 'No such session. لا توجد هذه الجلسة.' using errcode = 'KZ002';
        end if;
    end if;
    perform kazsocial_require_session_owner(p_tenant, p_actor, v_user);
    update user_sessions set revoked_at = now()
        where user_id = v_user and active_tenant = p_tenant and revoked_at is null
          and (p_session is null or id = p_session)
          and (p_keep is null or id <> p_keep);
    get diagnostics v_count = row_count;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'sessions.revoked', 'user', v_user::text,
        jsonb_build_object('count', v_count), p_trace);
    return v_count;
end;
$$;

-- A new secret, or a fresh second factor, for the member's own session.
create function kazsocial_change_session(
    p_tenant uuid, p_actor uuid, p_session uuid, p_hash bytea, p_second boolean)
    returns timestamptz
    language plpgsql security definer set search_path = public, pg_temp
    as $$
declare
    v_expires timestamptz;
begin
    perform kazsocial_bind_organisation(p_tenant);
    update user_sessions s
        set token_hash = coalesce(p_hash, token_hash),
            mfa_at = case when p_second then now() else mfa_at end
        where s.id = p_session and s.active_tenant = p_tenant and s.revoked_at is null
          and s.expires_at > now() and s.idle_expires_at > now()
          and current_setting('kazsocial.tenant_id')::uuid = p_tenant
          and s.user_id = (select user_id from members
                           where tenant_id = p_tenant and id = p_actor and status = 'active')
        returning s.expires_at into v_expires;
    if v_expires is null then
        raise exception 'No such session. لا توجد هذه الجلسة.' using errcode = 'KZ002';
    end if;
    return v_expires;
end;
$$;

-- A member who is suspended or removed loses their sessions here, and on
-- removal their keys, in the same transaction, whoever made the change.
create function kazsocial_cut_off_member()
    returns trigger
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    update user_sessions set revoked_at = now()
        where user_id = new.user_id and active_tenant = new.tenant_id and revoked_at is null;
    if new.status = 'removed' then
        update api_keys set revoked_at = now()
            where tenant_id = new.tenant_id and member_id = new.id and revoked_at is null;
    end if;
    return null;
end;
$$;
create trigger members_cut_off after update of status on members
    for each row when (new.status in ('suspended', 'removed') and old.status is distinct from new.status)
    execute function kazsocial_cut_off_member();

-- Rights that rise end the sessions, so the next one has a new secret. A
-- secret cannot be handed to a browser from here.
create function kazsocial_end_sessions_on_grant()
    returns trigger
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    update user_sessions set revoked_at = now()
        where active_tenant = new.tenant_id and revoked_at is null
          and user_id in (select user_id from members
                          where tenant_id = new.tenant_id and id = new.member_id);
    return null;
end;
$$;
create trigger member_roles_end_sessions after insert on member_roles
    for each row when (new.member_id is not null)
    execute function kazsocial_end_sessions_on_grant();

create function kazsocial_end_sessions_on_permission()
    returns trigger
    language plpgsql security definer set search_path = public, pg_temp
    as $$
begin
    update user_sessions set revoked_at = now()
        where active_tenant = new.tenant_id and revoked_at is null
          and user_id in (
              select m.user_id from member_roles g
              join members m on m.tenant_id = g.tenant_id and m.id = g.member_id
              where g.tenant_id = new.tenant_id and g.role_id = new.role_id);
    return null;
end;
$$;
create trigger role_permissions_end_sessions after insert on role_permissions
    for each row execute function kazsocial_end_sessions_on_permission();

-- keys and service accounts --------------------------------------------------

-- Refuses unless the member may make this key: nobody puts into a key a right
-- they do not hold for at least as long as the key.
create function kazsocial_require_key_maker(
    p_tenant uuid, p_actor uuid, p_kind text, p_scopes text[], p_workspace uuid,
    p_member uuid, p_expires timestamptz)
    returns void
    language plpgsql
    as $$
declare
    v_scope text;
begin
    if p_kind = 'personal' then
        perform kazsocial_require_permission(p_tenant, p_actor, 'api_key.own');
        if p_member is distinct from p_actor then
            raise exception 'A personal key is its owner''s. المفتاح الشخصي لصاحبه.'
                using errcode = 'insufficient_privilege', detail = 'api_key.own';
        end if;
    else
        perform kazsocial_require_permission(p_tenant, p_actor, 'api_key.manage');
    end if;
    foreach v_scope in array p_scopes loop
        if not kazsocial_member_holds_until(p_tenant, p_actor, v_scope, p_workspace, p_expires) then
            raise exception 'Nobody grants a permission they do not hold. لا يمنح أحد صلاحية لا يملكها.'
                using errcode = 'insufficient_privilege', detail = v_scope;
        end if;
    end loop;
end;
$$;

create function kazsocial_create_api_key(
    p_tenant uuid, p_actor uuid, p_id uuid, p_name text, p_kind text, p_prefix text,
    p_hash bytea, p_scopes text[], p_workspace uuid, p_account uuid, p_member uuid,
    p_expires timestamptz, p_trace text)
    returns void
    language plpgsql
    as $$
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_key_maker(
        p_tenant, p_actor, p_kind, p_scopes, p_workspace, p_member, p_expires);
    if (p_kind = 'service_account') <> (p_account is not null)
       or (p_account is not null and not exists (
            select 1 from service_accounts
            where tenant_id = p_tenant and id = p_account and not disabled))
       or (p_kind = 'workspace' and p_workspace is null) then
        raise exception 'No such account or workspace. لا يوجد حساب أو مساحة بهذا.'
            using errcode = 'KZ002';
    end if;
    insert into api_keys (
        id, tenant_id, name, kind, key_prefix, key_hash, scopes, workspace_id,
        service_account_id, member_id, created_by, expires_at)
    values (
        p_id, p_tenant, p_name, p_kind, p_prefix, p_hash, p_scopes, p_workspace,
        p_account, p_member, p_actor, p_expires);
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, p_workspace, 'api_key.created', 'api_key', p_id::text,
        jsonb_build_object('kind', p_kind, 'scopes', to_jsonb(p_scopes)), p_trace);
end;
$$;

-- The replacement has the old key's rights, checked again. The old one ends
-- after the overlap, or sooner if it already did.
create function kazsocial_rotate_api_key(
    p_tenant uuid, p_actor uuid, p_old uuid, p_id uuid, p_prefix text, p_hash bytea,
    p_overlap integer, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_key api_keys%rowtype;
begin
    perform kazsocial_access_lock(p_tenant);
    select * into v_key from api_keys
        where tenant_id = p_tenant and id = p_old and revoked_at is null
          and (expires_at is null or expires_at > now())
        for update;
    if not found then
        raise exception 'No such key. لا يوجد هذا المفتاح.' using errcode = 'KZ002';
    end if;
    perform kazsocial_create_api_key(
        p_tenant, p_actor, p_id, v_key.name, v_key.kind, p_prefix, p_hash, v_key.scopes,
        v_key.workspace_id, v_key.service_account_id, v_key.member_id, v_key.expires_at, p_trace);
    update api_keys
        set expires_at = least(expires_at, now() + make_interval(secs => p_overlap))
        where tenant_id = p_tenant and id = p_old;
end;
$$;

create function kazsocial_revoke_api_key(p_tenant uuid, p_actor uuid, p_key uuid, p_trace text)
    returns void
    language plpgsql
    as $$
declare
    v_member uuid;
begin
    perform kazsocial_access_lock(p_tenant);
    select member_id into v_member from api_keys where tenant_id = p_tenant and id = p_key;
    if not found then
        raise exception 'No such key. لا يوجد هذا المفتاح.' using errcode = 'KZ002';
    end if;
    if v_member is distinct from p_actor or not kazsocial_member_active(p_tenant, p_actor) then
        perform kazsocial_require_permission(p_tenant, p_actor, 'api_key.manage');
    end if;
    update api_keys set revoked_at = now()
        where tenant_id = p_tenant and id = p_key and revoked_at is null;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'api_key.revoked', 'api_key', p_key::text,
        '{}'::jsonb, p_trace);
end;
$$;

-- p_action: create, disable, enable or delete.
create function kazsocial_service_account(
    p_tenant uuid, p_actor uuid, p_id uuid, p_action text, p_name text, p_description text,
    p_trace text)
    returns void
    language plpgsql
    as $$
begin
    perform kazsocial_access_lock(p_tenant);
    perform kazsocial_require_permission(p_tenant, p_actor, 'service_account.manage');
    if p_action = 'create' then
        insert into service_accounts (id, tenant_id, name, description, created_by)
            values (p_id, p_tenant, p_name, p_description, p_actor)
            on conflict (tenant_id, name) do nothing;
        if not found then
            raise exception 'That name is taken. هذا الاسم مستخدم.' using errcode = 'KZ003';
        end if;
    else
        perform 1 from service_accounts where tenant_id = p_tenant and id = p_id for update;
        if not found then
            raise exception 'No such account. لا يوجد هذا الحساب.' using errcode = 'KZ002';
        end if;
        if p_action = 'delete' then
            update api_keys set revoked_at = now()
                where tenant_id = p_tenant and service_account_id = p_id and revoked_at is null;
            delete from service_accounts where tenant_id = p_tenant and id = p_id;
        elsif p_action in ('disable', 'enable') then
            update service_accounts set disabled = (p_action = 'disable')
                where tenant_id = p_tenant and id = p_id;
        else
            raise exception 'No such action.' using errcode = 'invalid_parameter_value';
        end if;
    end if;
    perform kazsocial_audit_append(
        p_tenant, 'member', p_actor, null, 'service_account.' || p_action, 'service_account',
        p_id::text, '{}'::jsonb, p_trace);
end;
$$;
