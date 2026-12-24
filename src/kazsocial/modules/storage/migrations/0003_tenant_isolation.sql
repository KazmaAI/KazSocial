-- 0003_tenant_isolation: the runtime's role sees only its own organisation.
--
-- tenants carries no tenant_id, so it had no row security: any role that could
-- select it read every organisation, and any role that could insert made one.
-- Row security is enabled and not forced. The database's owner, who migrates
-- and who creates organisations, is not limited. Every other role reads the one
-- row whose id its transaction is bound to, and has no policy to insert, update
-- or delete. Foreign keys are checked without row security, so they still hold.
--
-- The two questions that are asked before an organisation is bound run as the
-- owner and answer only ids and a yes or no.

alter function kazsocial_tenant_ids() security definer set search_path from current;

create function kazsocial_tenant_active(p_tenant uuid)
    returns boolean
    language sql
    stable
    security definer
    set search_path from current
    as $$
    select exists (select 1 from tenants where id = p_tenant and status = 'active');
$$;

alter table tenants enable row level security;
create policy tenants_own on tenants for select
    using (id = nullif(current_setting('kazsocial.tenant_id', true), '')::uuid);

-- The organisation's own writes and reads, for the module that sets one up.
-- The writes run as the caller, so only the owner's get past row security; the
-- check says so in a sentence before that.

create function kazsocial_require_database_owner()
    returns void
    language plpgsql
    as $$
begin
    if not pg_has_role(
        current_user,
        (select relowner from pg_class where oid = 'tenants'::regclass), 'usage') then
        raise exception 'Only the database owner changes organisations. مالك قاعدة البيانات وحده يغيّر الجهات.'
            using errcode = 'insufficient_privilege', detail = 'operator.tenants.manage';
    end if;
end;
$$;

-- False when the short name is taken.
create function kazsocial_insert_tenant(
    p_tenant uuid, p_slug text, p_name_en text, p_name_ar text, p_kind text,
    p_locale text, p_region text)
    returns boolean
    language plpgsql
    as $$
begin
    perform kazsocial_require_database_owner();
    insert into tenants (id, slug, name_en, name_ar, kind, default_locale, data_region)
        values (p_tenant, p_slug, p_name_en, p_name_ar, p_kind, p_locale, p_region)
        on conflict (slug) do nothing;
    return found;
end;
$$;

-- The status it had: null when there is no such organisation or it is past
-- suspending and resuming.
create function kazsocial_change_tenant_status(p_tenant uuid, p_status text)
    returns text
    language plpgsql
    as $$
declare
    v_old text;
begin
    perform kazsocial_require_database_owner();
    if p_status not in ('active', 'suspended') then
        return null;
    end if;
    select status into v_old from tenants where id = p_tenant for update;
    if v_old is null or v_old not in ('active', 'suspended') then
        return null;
    end if;
    if v_old <> p_status then
        update tenants
            set status = p_status,
                suspended_at = case when p_status = 'suspended' then now() end
            where id = p_tenant;
    end if;
    return v_old;
end;
$$;

-- One organisation as the caller may see it: row security applies.
create function kazsocial_tenant_profile(p_tenant uuid)
    returns table (
        id uuid, slug text, name_en text, name_ar text, kind text, status text,
        default_locale text, data_region text)
    language sql
    stable
    as $$
    select t.id, t.slug, t.name_en, t.name_ar, t.kind, t.status,
           t.default_locale, t.data_region
    from tenants t where t.id = p_tenant;
$$;
