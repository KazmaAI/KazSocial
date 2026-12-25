-- 0072_connect_attempt: a platform sign-in is finished only by the member who
-- began it, in the same browser session. The state is kept as a hash. It is
-- used once and it expires. A foreign member or session does not spend it.

create table conv_connect_attempts (
    id uuid primary key,
    tenant_id uuid not null references tenants (id),
    state_hash text not null,
    member_id uuid not null,
    session_id uuid not null,
    expires_at timestamptz not null,
    used_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, state_hash),
    unique (tenant_id, id)
);
create index conv_connect_attempts_tenant_idx on conv_connect_attempts (tenant_id, created_at);
create trigger conv_connect_attempts_touch before update on conv_connect_attempts
    for each row execute function kazsocial_touch_updated_at();
alter table conv_connect_attempts enable row level security;
alter table conv_connect_attempts force row level security;
create policy conv_connect_attempts_tenant on conv_connect_attempts using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- One word: ok, unknown, used, expired, other_member, other_session.
-- other_member and other_session leave the row unused.
create function kazsocial_claim_connect_attempt(
    p_tenant uuid, p_hash text, p_member uuid, p_session uuid)
    returns text
    language plpgsql
    as $$
declare
    v_id uuid;
    v_member uuid;
    v_session uuid;
    v_expires timestamptz;
    v_used timestamptz;
begin
    select id, member_id, session_id, expires_at, used_at
        into v_id, v_member, v_session, v_expires, v_used
    from conv_connect_attempts
    where tenant_id = p_tenant and state_hash = p_hash
    for update;
    if not found then
        return 'unknown';
    end if;
    if v_used is not null then
        return 'used';
    end if;
    if v_expires <= clock_timestamp() then
        return 'expired';
    end if;
    if v_member is distinct from p_member then
        return 'other_member';
    end if;
    if v_session is distinct from p_session then
        return 'other_session';
    end if;
    update conv_connect_attempts set used_at = clock_timestamp()
        where tenant_id = p_tenant and id = v_id and used_at is null;
    if not found then
        return 'used';
    end if;
    return 'ok';
end;
$$;
