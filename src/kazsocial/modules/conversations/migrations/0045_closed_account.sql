-- 0045_closed_account: a connection whose consent was withdrawn is closed for good.
--
-- The account row is the connection. withdrawn_at is set in the transaction that
-- notes what the platform said, and the row never opens again. Connecting the
-- same platform account later makes a new row. Requests to stop carry over to
-- it, and so does nothing else of what people wrote.
--
-- The order of locks, for every writer of these tables:
--   1. the conv_accounts row (for share to take in, for no key update to save, close
--      or erase);
--   2. the advisory locks of message ids and person ids, all of them, sorted;
--   3. rows.

alter table conv_accounts add column withdrawn_at timestamptz;
-- The first connection of this platform account in the organisation. Null on it.
alter table conv_accounts add column first_connection_id uuid;
alter table conv_accounts add constraint conv_accounts_closed_is_off
    check (withdrawn_at is null or status = 'disconnected');
alter table conv_accounts add foreign key (tenant_id, first_connection_id)
    references conv_accounts (tenant_id, id) on delete set null (first_connection_id);
-- One open row for a platform account, beside any number of closed ones.
alter table conv_accounts
    drop constraint conv_accounts_tenant_id_network_external_id_key;
create unique index conv_accounts_open_idx
    on conv_accounts (tenant_id, network, external_id) where withdrawn_at is null;
create index conv_accounts_platform_idx
    on conv_accounts (tenant_id, network, external_id);

create function kazsocial_closed_refused()
    returns trigger
    language plpgsql
    as $$
begin
    raise exception using
        errcode = 'check_violation',
        constraint = 'conv_account_closed',
        message = 'The consent of this account was withdrawn. It is closed for good. '
                  'سُحبت موافقة هذا الحساب وأُغلق نهائيا.';
end;
$$;

create trigger conv_accounts_closed
    before update on conv_accounts
    for each row when (OLD.withdrawn_at is not null and (
        NEW.withdrawn_at is distinct from OLD.withdrawn_at
        or NEW.status <> 'disconnected'
        or NEW.external_id is distinct from OLD.external_id
        or NEW.network is distinct from OLD.network))
    execute function kazsocial_closed_refused();

-- No message and no send is written for a closed account.
create function kazsocial_closed_takes_nothing()
    returns trigger
    language plpgsql
    as $$
declare
    closed timestamptz;
begin
    -- For share: a close under way commits first, and is then seen. The triggers
    -- that take the locks of ids run after this one, by their names.
    select withdrawn_at into closed from conv_accounts
        where tenant_id = NEW.tenant_id and id = NEW.account_id
        for share;
    if closed is not null then
        raise exception using
            errcode = 'check_violation',
            constraint = 'conv_account_closed',
            message = 'The consent of this account was withdrawn. It is closed for good. '
                      'سُحبت موافقة هذا الحساب وأُغلق نهائيا.';
    end if;
    return NEW;
end;
$$;

create trigger conv_interactions_closed before insert on conv_interactions
    for each row execute function kazsocial_closed_takes_nothing();
create trigger conv_publications_closed before insert on conv_publications
    for each row execute function kazsocial_closed_takes_nothing();

-- What still reaches a closed or disconnected account is kept as identifiers:
-- no name, and no platform's words.
create function kazsocial_disconnected_keeps_no_name()
    returns trigger
    language plpgsql
    as $$
begin
    if not exists (
        select 1 from conv_accounts
        where tenant_id = NEW.tenant_id and id = NEW.account_id
          and status = 'disconnected'
    ) then
        return NEW;
    end if;
    if TG_OP = 'INSERT' then
        NEW.handle := '';
        NEW.display_name := '';
        return NEW;
    end if;
    -- Nothing new comes in. What was there may still be cleared.
    if NEW.handle <> '' then
        NEW.handle := OLD.handle;
    end if;
    if NEW.display_name <> '' then
        NEW.display_name := OLD.display_name;
    end if;
    return NEW;
end;
$$;

create trigger conv_people_disconnected_names
    before insert or update of handle, display_name on conv_people
    for each row execute function kazsocial_disconnected_keeps_no_name();

create function kazsocial_disconnected_keeps_no_reason()
    returns trigger
    language plpgsql
    as $$
begin
    if NEW.reason <> '' and exists (
        select 1 from conv_accounts
        where tenant_id = NEW.tenant_id and id = NEW.account_id
          and status = 'disconnected'
    ) then
        NEW.reason := '';
    end if;
    return NEW;
end;
$$;

create trigger conv_delivery_reports_disconnected
    before insert or update of reason on conv_delivery_reports
    for each row execute function kazsocial_disconnected_keeps_no_reason();

-- Copies who asked to stop, was blocked or is restricted from one row of a
-- platform account to another: the platform's id of the person and the marks.
create function kazsocial_carry_stops(
    p_tenant uuid, p_from uuid, p_to uuid, p_external text)
    returns void
    language sql
    as $$
    insert into conv_people (
        id, tenant_id, account_id, network, external_user_id, handle, display_name,
        tags, restricted, blocked_us, block_changed_at, first_seen, last_seen)
    select gen_random_uuid(), p.tenant_id, p_to, p.network, p.external_user_id, '', '',
        case when 'never_reply' = any (p.tags)
             then array['never_reply'] else '{}'::text[] end,
        p.restricted, p.blocked_us, p.block_changed_at, p.first_seen, p.last_seen
    from conv_people p
    where p.tenant_id = p_tenant and p.account_id = p_from
      and (p_external is null or p.external_user_id = p_external)
      -- A blocked person who came back was moved aside: the new row has the block.
      and p.external_user_id <> 'gone:' || p.id::text
      and ('never_reply' = any (p.tags) or p.restricted or p.block_changed_at is not null)
    order by p.external_user_id
    on conflict (tenant_id, account_id, external_user_id) do update set
        tags = case
            when 'never_reply' = any (excluded.tags)
                 and not ('never_reply' = any (conv_people.tags))
            then array_append(conv_people.tags, 'never_reply')
            else conv_people.tags end,
        restricted = conv_people.restricted or excluded.restricted,
        blocked_us = case
            when excluded.block_changed_at is not null and (
                conv_people.block_changed_at is null
                or excluded.block_changed_at >= conv_people.block_changed_at)
            then excluded.blocked_us else conv_people.blocked_us end,
        block_changed_at = greatest(conv_people.block_changed_at, excluded.block_changed_at)
$$;

create function kazsocial_new_connection()
    returns trigger
    language plpgsql
    as $$
declare
    earlier record;
begin
    -- The open row first. One that is being closed is waited for, so the search
    -- below, a new statement, finds it closed.
    perform 1 from conv_accounts
        where tenant_id = NEW.tenant_id and network = NEW.network
          and external_id = NEW.external_id and withdrawn_at is null
        for no key update;
    select coalesce(first_connection_id, id) as first_id, webhook_path_hash into earlier
        from conv_accounts
        where tenant_id = NEW.tenant_id and network = NEW.network
          and external_id = NEW.external_id and withdrawn_at is not null
        order by withdrawn_at desc, id
        limit 1;
    if found then
        NEW.first_connection_id := earlier.first_id;
        -- The address the platform already sends to. Not history.
        NEW.webhook_path_hash := coalesce(NEW.webhook_path_hash, earlier.webhook_path_hash);
    else
        NEW.first_connection_id := null;
    end if;
    return NEW;
end;
$$;

create trigger conv_accounts_new_connection before insert on conv_accounts
    for each row execute function kazsocial_new_connection();

create function kazsocial_carry_to_new_connection()
    returns trigger
    language plpgsql
    as $$
declare
    earlier uuid;
begin
    -- For update: a writer of one of these rows' people finishes first, or
    -- starts after this and sees the new row.
    for earlier in
        select id from conv_accounts
        where tenant_id = NEW.tenant_id and network = NEW.network
          and external_id = NEW.external_id and withdrawn_at is not null
        order by withdrawn_at, id
        for update
    loop
        perform kazsocial_carry_stops(NEW.tenant_id, earlier, NEW.id, null);
    end loop;
    return NEW;
end;
$$;

create trigger conv_accounts_carry after insert on conv_accounts
    for each row when (NEW.first_connection_id is not null)
    execute function kazsocial_carry_to_new_connection();

-- A request to stop that reaches a closed row later follows to the open one.
create function kazsocial_stop_follows()
    returns trigger
    language plpgsql
    as $$
declare
    mine record;
    open_row uuid;
begin
    select withdrawn_at, network, external_id into mine from conv_accounts
        where tenant_id = NEW.tenant_id and id = NEW.account_id
        for key share;
    if mine.withdrawn_at is null then
        return NEW;
    end if;
    select id into open_row from conv_accounts
        where tenant_id = NEW.tenant_id and network = mine.network
          and external_id = mine.external_id and withdrawn_at is null;
    if open_row is not null then
        perform kazsocial_carry_stops(
            NEW.tenant_id, NEW.account_id, open_row, NEW.external_user_id);
    end if;
    return NEW;
end;
$$;

create trigger conv_people_stop_follows
    after insert or update of tags, restricted, blocked_us, block_changed_at on conv_people
    for each row when (
        'never_reply' = any (NEW.tags) or NEW.restricted or NEW.block_changed_at is not null)
    execute function kazsocial_stop_follows();

-- The key of one platform message's answer, the same on every connection of the
-- account. The same digest the application computes (flows).
create function kazsocial_answer_key(p_tenant uuid, p_interaction uuid)
    returns text
    language sql
    stable
    as $$
    select encode(sha256(convert_to(
        coalesce(a.first_connection_id, a.id)::text || ':' || i.external_id, 'UTF8')), 'hex')
    from conv_interactions i
    join conv_accounts a on a.tenant_id = i.tenant_id and a.id = i.account_id
    where i.tenant_id = p_tenant and i.id = p_interaction
$$;

-- The handoff also refuses a closed account. Otherwise as 0040.
create or replace function kazsocial_dispatch_revoked(
    p_tenant uuid, p_interaction uuid, p_draft uuid, p_people uuid[]
) returns text
language sql
stable
as $$
    select case
        when not kazsocial_tenant_active(p_tenant) then 'suspended'
        when i.id is null or i.deleted_on_network_at is not null then 'deleted'
        when exists (
            select 1 from conv_accounts a
                where a.tenant_id = p_tenant and a.id = i.account_id
                  and a.withdrawn_at is not null
        ) then 'closed'
        when exists (
            select 1 from conv_people p
                where p.tenant_id = p_tenant and p.id = any (p_people) and p.restricted
        ) then 'restricted'
        when exists (
            select 1 from conv_people p
                where p.tenant_id = p_tenant and p.id = any (p_people) and p.blocked_us
        ) then 'blocked'
        when exists (
            select 1 from conv_people p
                where p.tenant_id = p_tenant and p.id = any (p_people)
                  and 'never_reply' = any (p.tags)
        ) then 'opted_out'
        when exists (
            select 1 from conv_drafts d
                where d.tenant_id = p_tenant and d.id = p_draft
                  and d.superseded_at is not null
        ) then 'edited'
        when i.source_erased_at is not null or exists (
            select 1 from conv_drafts d
                where d.tenant_id = p_tenant and d.id = p_draft
                  and d.source_erased_at is not null
        ) then 'erased'
        when exists (
            select 1 from conv_threads t
                where t.tenant_id = p_tenant and t.id = i.conversation_id
                  and t.status = 'blocked'
        ) then 'thread'
        -- Not an end: the send waits for that post's outcome.
        when exists (
            select 1 from conv_opt_out_reports r
                join conv_people p on p.tenant_id = r.tenant_id
                    and p.account_id = r.account_id
                    and p.external_user_id = r.external_user_id
                join conv_publications o on o.tenant_id = r.tenant_id
                    and o.account_id = r.account_id and o.id = any (r.candidates)
                where p.tenant_id = p_tenant and p.id = any (p_people)
                  and r.reported_at >= now() - interval '30 days'
                  and o.external_id is null
                  and o.state in ('pending', 'outcome_unknown')
        ) then 'stop_pending'
        else ''
    end
    from (select 1) as here
    left join conv_interactions i on i.tenant_id = p_tenant and i.id = p_interaction;
$$;

-- Taken in the WHERE of an update of a publication, so that the locks of the ids
-- its triggers take are held before its row is.
create function kazsocial_hold_publication(
    p_tenant uuid, p_account uuid, p_external text, p_published boolean)
    returns boolean
    language plpgsql
    volatile
    as $$
begin
    -- The empty id first, as intake sorts it: the posts that went out without one.
    if p_published then
        perform kazsocial_hold_external(p_tenant, p_account, '');
    end if;
    if p_external !~ '^\s*$' then
        perform kazsocial_hold_external(p_tenant, p_account, p_external);
    end if;
    return true;
end;
$$;

-- As 0020, with those locks taken before the row.
create or replace function kazsocial_settle_effect_publication(
    p_tenant uuid, p_effect uuid, p_account uuid, p_state text, p_external text, p_detail text
) returns void
language plpgsql
as $$
declare
    v_target uuid;
    v_external text := p_external;
begin
    select id into v_target from conv_publications
        where tenant_id = p_tenant and effect_id = p_effect and account_id = p_account
          and state <> 'deleted'
          and kazsocial_hold_publication(
              p_tenant, p_account, p_external, p_state = 'published')
        order by created_at desc, id desc
        limit 1
        for update;
    if v_target is null then
        return;
    end if;
    update conv_publications
        set state = 'failed'
        where tenant_id = p_tenant and effect_id = p_effect and account_id = p_account
          and id <> v_target and state in ('pending', 'outcome_unknown');
    if exists (
        select 1 from conv_publications
            where tenant_id = p_tenant and account_id = p_account
              and external_id = p_external and id <> v_target
    ) then
        v_external := null;
    end if;
    update conv_publications
        set state = p_state,
            external_id = coalesce(v_external, external_id),
            detail = p_detail,
            published_at = case
                when p_state = 'published' then coalesce(published_at, now())
                else published_at
            end
        where tenant_id = p_tenant and id = v_target
          and (p_state = 'published' or state in ('pending', 'outcome_unknown'));
end;
$$;

-- 0044 asked every worker pass what was gone and not cleared. The note of a send
-- now writes the deletion itself.
drop function kazsocial_gone_not_cleared(uuid, text);
drop index conv_publications_failed_idx;
