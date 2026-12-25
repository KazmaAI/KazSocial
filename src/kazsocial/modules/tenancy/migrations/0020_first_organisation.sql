-- 0020_first_organisation: the first organisation is made once. The code the
-- server prints is kept only as a hash. Two callers at the same moment take
-- one lock; the second finds an organisation and stores nothing.

create table setup_codes (
    id uuid primary key,
    code_hash text not null,
    expires_at timestamptz not null,
    sole int not null unique default 1 check (sole = 1),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create trigger setup_codes_touch before update on setup_codes
    for each row execute function kazsocial_touch_updated_at();

-- The platform row that holds sealed seeds is not an organisation.
create function kazsocial_an_organisation_exists()
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from members m
        join member_roles g on g.tenant_id = m.tenant_id and g.member_id = m.id
        join roles r on r.tenant_id = g.tenant_id and r.id = g.role_id
        where r.key = 'owner' and m.status = 'active'
    );
$$;

create function kazsocial_put_setup_code(p_id uuid, p_hash text, p_expires timestamptz)
    returns boolean
    language plpgsql
    as $$
begin
    perform kazsocial_require_database_owner();
    if kazsocial_an_organisation_exists() then
        return false;
    end if;
    insert into setup_codes (id, code_hash, expires_at)
        values (p_id, p_hash, p_expires)
        on conflict (sole) do update
            set code_hash = excluded.code_hash, expires_at = excluded.expires_at;
    return true;
end;
$$;

create function kazsocial_lock_first_organisation()
    returns void
    language plpgsql
    as $$
begin
    perform kazsocial_require_database_owner();
    -- One lock for the whole installation. Held until this transaction ends.
    perform pg_advisory_xact_lock(4815162342);
    if kazsocial_an_organisation_exists() then
        raise exception 'An organisation is already there. توجد جهة من قبل.'
            using errcode = 'KZ014';
    end if;
end;
$$;

create function kazsocial_take_setup_code(p_hash text)
    returns void
    language plpgsql
    as $$
begin
    if not exists (
        select 1 from setup_codes
        where sole = 1 and code_hash = p_hash and expires_at > clock_timestamp()
    ) then
        raise exception 'That code cannot be used. لا يمكن استخدام هذا الرمز.'
            using errcode = 'KZ015';
    end if;
    delete from setup_codes where sole = 1;
end;
$$;
