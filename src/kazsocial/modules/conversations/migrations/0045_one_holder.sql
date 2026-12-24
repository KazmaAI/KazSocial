-- 0045_one_holder: one platform account is held by one organisation.
--
-- A holder is the organisation with a connected account of that platform and
-- id. Its row is made and removed by a trigger on conv_accounts, in the
-- transaction of the save that connects or disconnects it, so every writer is
-- covered. The unique index over every organisation's rows refuses a second
-- one. The key is a digest, so the row names no account.

create table conv_account_holders (
    id uuid primary key,
    tenant_id uuid not null references tenants (id) on delete cascade,
    account_key text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create unique index conv_account_holders_one_idx on conv_account_holders (account_key);
create index conv_account_holders_tenant_idx on conv_account_holders (tenant_id, account_key);
alter table conv_account_holders enable row level security;
alter table conv_account_holders force row level security;
create policy conv_account_holders_tenant on conv_account_holders using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Without the platform's id an account could not be held.
alter table conv_accounts add constraint conv_accounts_named
    check (status = 'disconnected' or btrim(external_id) <> '');

create function kazsocial_account_key(p_network text, p_external text)
    returns text
    language sql
    immutable
    set search_path = public, pg_temp
    as $$
    select encode(sha256(convert_to(p_network || chr(10) || p_external, 'UTF8')), 'hex')
$$;

-- It binds the row's organisation, because forced row security binds the owner
-- too, and puts the caller's binding back.
create function kazsocial_keep_one_holder()
    returns trigger
    language plpgsql
    security definer
    set search_path = public, pg_temp
    as $$
declare
    v_bound text := coalesce(current_setting('kazsocial.tenant_id', true), '');
    v_tenant uuid;
    v_old text;
    v_new text;
begin
    if TG_OP <> 'INSERT' then
        v_tenant := OLD.tenant_id;
        if OLD.status <> 'disconnected' then
            v_old := kazsocial_account_key(OLD.network, OLD.external_id);
        end if;
    end if;
    if TG_OP <> 'DELETE' then
        v_tenant := NEW.tenant_id;
        if NEW.status <> 'disconnected' then
            v_new := kazsocial_account_key(NEW.network, NEW.external_id);
        end if;
    end if;
    if v_old is not distinct from v_new then
        return null;
    end if;
    perform set_config('kazsocial.tenant_id', v_tenant::text, true);
    delete from conv_account_holders where tenant_id = v_tenant and account_key = v_old;
    if v_new is not null then
        insert into conv_account_holders (id, tenant_id, account_key)
            values (gen_random_uuid(), v_tenant, v_new);
    end if;
    perform set_config('kazsocial.tenant_id', v_bound, true);
    return null;
end;
$$;

create trigger conv_accounts_one_holder
    after insert or update or delete on conv_accounts
    for each row execute function kazsocial_keep_one_holder();
