-- 0045_one_holder: one platform account is held by one organisation.
--
-- A holder is an organisation with a connected account of that platform and
-- id. Its row is made and removed by a trigger on conv_accounts, in the
-- transaction of the save that connects or disconnects it, so every writer is
-- covered. A second organisation is refused. Where an upgrade finds two
-- organisations holding one account, both keep their rows, marked contested:
-- neither is its holder until one disconnects. The key is a digest, so the row
-- names no account.

create table conv_account_holders (
    id uuid primary key,
    tenant_id uuid not null references tenants (id) on delete cascade,
    account_key text not null,
    contested boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create unique index conv_account_holders_own_idx
    on conv_account_holders (tenant_id, account_key);
create unique index conv_account_holders_one_idx
    on conv_account_holders (account_key) where not contested;
alter table conv_account_holders enable row level security;
alter table conv_account_holders force row level security;
create policy conv_account_holders_tenant on conv_account_holders using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

create function kazsocial_account_key(p_network text, p_external text)
    returns text
    language sql
    immutable
    set search_path = public, pg_temp
    as $$
    select encode(sha256(convert_to(p_network || chr(10) || p_external, 'UTF8')), 'hex')
$$;

-- The organisations that have a row for the key, p_tenant left out. It binds
-- each organisation in turn, because forced row security binds the owner too,
-- and names the tenant in the query, because a superuser is not bound. The
-- caller's binding is put back.
create function kazsocial_other_holders(p_tenant uuid, p_key text)
    returns setof uuid
    language plpgsql
    security definer
    set search_path = public, pg_temp
    as $$
declare
    v_bound text := coalesce(current_setting('kazsocial.tenant_id', true), '');
    v_other uuid;
begin
    for v_other in select kazsocial_tenant_ids() loop
        continue when v_other is not distinct from p_tenant;
        perform set_config('kazsocial.tenant_id', v_other::text, true);
        if exists (select 1 from conv_account_holders
                   where tenant_id = v_other and account_key = p_key) then
            return next v_other;
        end if;
    end loop;
    perform set_config('kazsocial.tenant_id', v_bound, true);
end;
$$;

-- How many accounts have no holder because two organisations hold them.
create function kazsocial_contested_accounts()
    returns bigint
    language plpgsql
    security definer
    set search_path = public, pg_temp
    as $$
declare
    v_bound text := coalesce(current_setting('kazsocial.tenant_id', true), '');
    v_tenant uuid;
    v_keys text[] := '{}';
begin
    for v_tenant in select kazsocial_tenant_ids() loop
        perform set_config('kazsocial.tenant_id', v_tenant::text, true);
        v_keys := v_keys || array(select account_key from conv_account_holders
                                  where tenant_id = v_tenant and contested);
    end loop;
    perform set_config('kazsocial.tenant_id', v_bound, true);
    return (select count(distinct k) from unnest(v_keys) as k);
end;
$$;

-- p_upgrade: an account that was already connected, which is never refused.
create function kazsocial_hold_account(
    p_tenant uuid, p_key text, p_upgrade boolean)
    returns void
    language plpgsql
    security definer
    set search_path = public, pg_temp
    as $$
declare
    v_bound text := coalesce(current_setting('kazsocial.tenant_id', true), '');
    v_others uuid[];
    v_other uuid;
begin
    -- One organisation at a time decides about one account.
    perform pg_advisory_xact_lock(hashtextextended(p_key, 0));
    v_others := array(select kazsocial_other_holders(p_tenant, p_key));
    if cardinality(v_others) > 0 and not p_upgrade then
        raise exception using
            errcode = 'unique_violation',
            constraint = 'conv_account_one_holder',
            message = 'This platform account is already connected on this installation. '
                      'هذا الحساب على المنصة متصل بالفعل في هذا التثبيت.';
    end if;
    foreach v_other in array v_others loop
        perform set_config('kazsocial.tenant_id', v_other::text, true);
        update conv_account_holders set contested = true, updated_at = now()
            where tenant_id = v_other and account_key = p_key;
    end loop;
    perform set_config('kazsocial.tenant_id', p_tenant::text, true);
    insert into conv_account_holders (id, tenant_id, account_key, contested)
        values (gen_random_uuid(), p_tenant, p_key, cardinality(v_others) > 0)
        on conflict (tenant_id, account_key) do nothing;
    perform set_config('kazsocial.tenant_id', v_bound, true);
end;
$$;

create function kazsocial_release_account(p_tenant uuid, p_key text)
    returns void
    language plpgsql
    security definer
    set search_path = public, pg_temp
    as $$
declare
    v_bound text := coalesce(current_setting('kazsocial.tenant_id', true), '');
    v_others uuid[];
begin
    perform pg_advisory_xact_lock(hashtextextended(p_key, 0));
    perform set_config('kazsocial.tenant_id', p_tenant::text, true);
    delete from conv_account_holders where tenant_id = p_tenant and account_key = p_key;
    v_others := array(select kazsocial_other_holders(p_tenant, p_key));
    -- The one that is left holds it now.
    if cardinality(v_others) = 1 then
        perform set_config('kazsocial.tenant_id', v_others[1]::text, true);
        update conv_account_holders set contested = false, updated_at = now()
            where tenant_id = v_others[1] and account_key = p_key;
    end if;
    perform set_config('kazsocial.tenant_id', v_bound, true);
end;
$$;

-- Only the trigger and this migration decide who holds an account.
revoke execute on function kazsocial_hold_account(uuid, text, boolean) from public;
revoke execute on function kazsocial_release_account(uuid, text) from public;
revoke execute on function kazsocial_other_holders(uuid, text) from public;

create function kazsocial_keep_one_holder()
    returns trigger
    language plpgsql
    security definer
    set search_path = public, pg_temp
    as $$
declare
    v_old text;
    v_new text;
begin
    if TG_OP <> 'INSERT' then
        if OLD.status <> 'disconnected' and OLD.external_id <> '' then
            v_old := kazsocial_account_key(OLD.network, OLD.external_id);
        end if;
    end if;
    if TG_OP <> 'DELETE' then
        if NEW.status <> 'disconnected' and NEW.external_id <> '' then
            v_new := kazsocial_account_key(NEW.network, NEW.external_id);
        end if;
    end if;
    if v_old is not distinct from v_new then
        return null;
    end if;
    if v_old is not null then
        perform kazsocial_release_account(OLD.tenant_id, v_old);
    end if;
    if v_new is not null then
        perform kazsocial_hold_account(NEW.tenant_id, v_new, false);
    end if;
    return null;
end;
$$;

create trigger conv_accounts_one_holder
    after insert or update or delete on conv_accounts
    for each row execute function kazsocial_keep_one_holder();

-- The accounts connected before this rule. Run again, it changes nothing.
create function kazsocial_adopt_account_holders()
    returns void
    language plpgsql
    security definer
    set search_path = public, pg_temp
    as $$
declare
    v_bound text := coalesce(current_setting('kazsocial.tenant_id', true), '');
    v_tenant uuid;
    v_key text;
begin
    for v_tenant in select kazsocial_tenant_ids() loop
        perform set_config('kazsocial.tenant_id', v_tenant::text, true);
        for v_key in
            select kazsocial_account_key(network, external_id) from conv_accounts
            where tenant_id = v_tenant and status <> 'disconnected' and external_id <> ''
        loop
            perform kazsocial_hold_account(v_tenant, v_key, true);
            perform set_config('kazsocial.tenant_id', v_tenant::text, true);
        end loop;
    end loop;
    perform set_config('kazsocial.tenant_id', v_bound, true);
end;
$$;

revoke execute on function kazsocial_adopt_account_holders() from public;

select kazsocial_adopt_account_holders();
