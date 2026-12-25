-- 0049_closed_account: a connection whose consent was withdrawn is closed for good.
--
-- The account row is the connection. What the platform said is noted first
-- (conv_platform_notes); closing sets withdrawn_at, and the row never opens again. Connecting the
-- same platform account later makes a new row. Requests to stop carry over to
-- it, and so does nothing else of what people wrote.
--
-- What belongs to the PLATFORM ACCOUNT, all its connections in this
-- organisation, and what to ONE connection. Every query that reads the first
-- kind reaches the other rows through kazsocial_connections, or reads copies
-- that the triggers below keep on each row. No query has a test of its own.
--
--   Of the platform account: requests to stop, blocks and restrictions; the
--   deletions the platform said (of a message or a person) and the ids of
--   edits they may name; what was published there, which of it still has no id
--   or outcome, the delivery reports and the requests to stop that wait for
--   one; answer reservations and the attempts that may still land.
--
--   Of one connection: words, people's names, cursors, credentials, work.
--
-- Each of the platform account's facts that can be told twice has ONE write,
-- which keeps the strictest or latest: a deletion (kazsocial_note_deletion),
-- an edit's time (kazsocial_keep_edit), a stop, block or restriction
-- (kazsocial_carry_stops). Storing, carrying and following all use it.
--
-- A tombstone this core wrote only to erase an account has no platform_at: it
-- is of the connection, and the same message delivered to a new one may be
-- stored. platform_at is when the platform said the deletion, and only that
-- follows to the other connections.
--
-- The order of locks, for every writer of these tables:
--   0. to make, close or renew a connection: the platform account
--      (kazsocial_hold_platform), before the first lookup;
--   1. the conv_accounts row (for share to take in, for no key update to save,
--      close or erase);
--   2. the advisory locks of message, person and publication ids, all of them,
--      sorted, under the first connection's id (kazsocial_hold_ids);
--   3. rows.

alter table conv_accounts add column withdrawn_at timestamptz;
-- The first connection of this platform account in the organisation. Null on it.
alter table conv_accounts add column first_connection_id uuid;
alter table conv_accounts add constraint conv_accounts_closed_is_off
    check (withdrawn_at is null or status = 'disconnected');
alter table conv_accounts add foreign key (tenant_id, first_connection_id)
    references conv_accounts (tenant_id, id) on delete set null (first_connection_id);
-- When the platform said it is deleted. Null where only this core erased.
alter table conv_network_deletions add column platform_at timestamptz;
-- Where a scheduled erasing goes on from: the last person and message tried.
alter table conv_accounts add column erase_after_person text;
alter table conv_accounts add column erase_after_message text;

-- One connection's rows, the others of its platform account with it.
create function kazsocial_connections(p_tenant uuid, p_account uuid)
    returns setof uuid
    language sql
    stable
    as $$
    select o.id from conv_accounts a
    join conv_accounts o on o.tenant_id = a.tenant_id
        and coalesce(o.first_connection_id, o.id) = coalesce(a.first_connection_id, a.id)
    where a.tenant_id = p_tenant and a.id = p_account
    order by o.id
$$;

-- One platform message, as each connection stored it.
create function kazsocial_message_copies(p_tenant uuid, p_interaction uuid)
    returns table (account_id uuid, interaction_id uuid)
    language sql
    stable
    as $$
    select o.account_id, o.id from conv_interactions i
    join conv_interactions o on o.tenant_id = i.tenant_id and o.external_id = i.external_id
        and o.account_id in (select kazsocial_connections(i.tenant_id, i.account_id))
    where i.tenant_id = p_tenant and i.id = p_interaction
$$;

-- THE ONE LOCK OF AN ID. A message's id, a person's id and a publication's id
-- are held under the FIRST connection of the platform account, so one lock
-- serves every connection, and what follows to the others takes none. All names
-- of one call in one order, before rows. A name in a "seen" list only is shared.
create function kazsocial_hold_ids(
    p_tenant uuid, p_account uuid, p_messages text[], p_people text[],
    p_seen_messages text[] default '{}', p_seen_people text[] default '{}')
    returns void
    language plpgsql
    set search_path = public, pg_temp
    as $$
declare
    v_first uuid;
    v_lock record;
begin
    select coalesce(first_connection_id, id) into v_first from conv_accounts
        where tenant_id = p_tenant and id = p_account;
    v_first := coalesce(v_first, p_account);
    for v_lock in
        select names.key, bool_or(names.alone) as alone from (
            select 'kazsocial-intake:' || p_tenant || ':' || v_first || ':' || n as key,
                   true as alone from unnest(p_messages) n
            union all
            select 'kazsocial-person:' || p_tenant || ':' || v_first || ':' || n, true
                from unnest(p_people) n
            union all
            select 'kazsocial-intake:' || p_tenant || ':' || v_first || ':' || n, false
                from unnest(p_seen_messages) n
            union all
            select 'kazsocial-person:' || p_tenant || ':' || v_first || ':' || n, false
                from unnest(p_seen_people) n
        ) names
        where names.key is not null
        group by names.key
        order by names.key collate "C"
    loop
        if v_lock.alone then
            perform pg_advisory_xact_lock(hashtextextended(v_lock.key, 0));
        else
            perform pg_advisory_xact_lock_shared(hashtextextended(v_lock.key, 0));
        end if;
    end loop;
end;
$$;

-- As 0022: every trigger that holds one message's id holds it by the rule above.
create or replace function kazsocial_hold_external(p_tenant uuid, p_account uuid, p_external text)
    returns void
    language sql
    as $$
    select kazsocial_hold_ids(p_tenant, p_account, array[p_external], '{}')
$$;

-- What a platform said that ends the right to send: the account's consent is
-- withdrawn, or the message is gone. Written first, alone, in its own short
-- transaction, before the publication, the journal or the closing; it stops
-- from that commit on. Ids only, never deleted. applied_at is set by the
-- transaction that closes or clears, and by nothing else.
create table conv_platform_notes (
    id uuid primary key default gen_random_uuid(),
    tenant_id uuid not null references tenants (id),
    account_id uuid not null,
    interaction_id uuid,
    said text not null check (said in ('withdrawn', 'gone')),
    said_at timestamptz not null default now(),
    applied_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (tenant_id, id),
    check ((said = 'gone') = (interaction_id is not null)),
    foreign key (tenant_id, account_id) references conv_accounts (tenant_id, id) on delete cascade,
    foreign key (tenant_id, interaction_id)
        references conv_interactions (tenant_id, id) on delete cascade
);
create unique index conv_platform_notes_one on conv_platform_notes (
    tenant_id, account_id,
    coalesce(interaction_id, '00000000-0000-0000-0000-000000000000'::uuid));
create index conv_platform_notes_open_idx on conv_platform_notes (tenant_id, updated_at)
    where applied_at is null;
create trigger conv_platform_notes_touch before update on conv_platform_notes
    for each row execute function kazsocial_touch_updated_at();
alter table conv_platform_notes enable row level security;
alter table conv_platform_notes force row level security;
create policy conv_platform_notes_tenant on conv_platform_notes using (tenant_id = current_setting('kazsocial.tenant_id')::uuid) with check (tenant_id = current_setting('kazsocial.tenant_id')::uuid);

-- Whether a note stops this account, or this message on any connection.
create function kazsocial_platform_noted(p_tenant uuid, p_account uuid, p_interaction uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_platform_notes
        where tenant_id = p_tenant and account_id = p_account and said = 'withdrawn'
    ) or exists (
        select 1 from conv_platform_notes
        where tenant_id = p_tenant and said = 'gone' and interaction_id in (
            select c.interaction_id from kazsocial_message_copies(p_tenant, p_interaction) c)
    )
$$;

-- Stored words go, with what was drafted and waiting for them. None come in.
create function kazsocial_withdraw_words(p_tenant uuid, p_interaction uuid, p_edited_at timestamptz)
    returns void
    language plpgsql
    as $$
begin
    update conv_interactions set text = '', text_expires_at = null, edited_at = p_edited_at,
        revision = revision + 1, text_digest = null
        where tenant_id = p_tenant and id = p_interaction;
    update conv_drafts set superseded_at = now(),
        state = case when state in ('published', 'rejected', 'discarded') then state
                     else 'discarded' end
        where tenant_id = p_tenant and in_reply_to_id = p_interaction and superseded_at is null;
    delete from conv_reply_tokens where tenant_id = p_tenant and interaction_id = p_interaction;
    update conv_intake_work set status = 'cancelled', claimed_at = null, claim_token = null,
        claim_expires_at = null, next_attempt_at = null, last_error = 'the message was edited'
        where tenant_id = p_tenant and interaction_id = p_interaction and status <> 'done';
end;
$$;

create function kazsocial_hold_platform(p_tenant uuid, p_network text, p_external text)
    returns void
    language sql
    as $$
    select pg_advisory_xact_lock(hashtextextended(
        'kazsocial-platform:' || p_tenant || ':' || p_network || ':' || p_external, 0))
$$;

create function kazsocial_hold_platform_of(p_tenant uuid, p_account uuid)
    returns void
    language plpgsql
    as $$
declare
    found_row record;
begin
    select network, external_id into found_row from conv_accounts
        where tenant_id = p_tenant and id = p_account;
    if found then
        perform kazsocial_hold_platform(p_tenant, found_row.network, found_row.external_id);
    end if;
end;
$$;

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
declare
    held text;
begin
    -- For share, for every writer of people: an erasing does not pass a person
    -- it cannot see yet, and a close under way commits first.
    select status into held from conv_accounts
        where tenant_id = NEW.tenant_id and id = NEW.account_id
        for share;
    if held is distinct from 'disconnected' then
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
            when excluded.block_changed_at is null then conv_people.blocked_us
            when conv_people.block_changed_at is null
                or excluded.block_changed_at > conv_people.block_changed_at
            then excluded.blocked_us
            when excluded.block_changed_at = conv_people.block_changed_at
            then conv_people.blocked_us or excluded.blocked_us
            else conv_people.blocked_us end,
        block_changed_at = greatest(conv_people.block_changed_at, excluded.block_changed_at)
$$;

create function kazsocial_account_closed(p_tenant uuid, p_account uuid)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_accounts
        where tenant_id = p_tenant and id = p_account and withdrawn_at is not null)
$$;

-- A platform id in the one form it is stored and compared in (as the intake's
-- own cleaning: one too long for an index is its digest). The journal keeps the
-- id as the platform gave it.
create function kazsocial_platform_id(p_id text)
    returns text
    language sql
    immutable
    as $$
    select case when octet_length(p_id) <= 1024 then p_id
        else 'unreadable:' || encode(sha256(convert_to(p_id, 'UTF8')), 'hex') end
$$;

-- THE ONE WRITE OF A DELETION: from a report, an erasing, a carry or a follow.
-- Each fact keeps its strictest or latest value: deleted content stays deleted,
-- the cutoff only moves later, and the platform's own time (null: only an
-- erasing of ours) advances on its own, whatever the cutoff. A later cutoff
-- ends an earlier return. Looked up first: the table's trigger erases on an
-- insert that would only conflict.
create function kazsocial_note_deletion(
    p_tenant uuid, p_account uuid, p_external text, p_subject text, p_kind text,
    p_at timestamptz, p_platform timestamptz)
    returns void
    language plpgsql
    as $$
declare
    held uuid;
begin
    select id into held from conv_network_deletions
        where tenant_id = p_tenant and account_id = p_account
          and external_id = p_external and subject = p_subject
        for update;
    if held is null then
        insert into conv_network_deletions
            (id, tenant_id, account_id, external_id, subject, kind, network_at, platform_at)
            values (gen_random_uuid(), p_tenant, p_account, p_external, p_subject, p_kind,
                    p_at, p_platform)
            on conflict (tenant_id, account_id, external_id, subject) do nothing
            returning id into held;
        if held is not null then
            return;
        end if;
    end if;
    update conv_network_deletions d set
        kind = case when d.kind = 'deleted' then d.kind else p_kind end,
        lifted_at = case when p_at > d.network_at then null else d.lifted_at end,
        network_at = greatest(d.network_at, p_at),
        platform_at = greatest(d.platform_at, p_platform)
        where d.tenant_id = p_tenant and d.account_id = p_account
          and d.external_id = p_external and d.subject = p_subject
          and ((d.kind <> 'deleted' and d.kind <> p_kind)
               or p_at > d.network_at
               or (p_platform is not null
                   and (d.platform_at is null or p_platform > d.platform_at)));
end;
$$;

-- Copies what the platform said is deleted from one row of a platform account to
-- another. Ids only. The other row's triggers clear what it holds of them.
create function kazsocial_carry_deletions(
    p_tenant uuid, p_from uuid, p_to uuid, p_external text, p_subject text)
    returns void
    language plpgsql
    as $$
declare
    said record;
begin
    for said in
        select external_id, subject, kind, platform_at, lifted_at from conv_network_deletions
        where tenant_id = p_tenant and account_id = p_from and platform_at is not null
          and (p_external is null or (external_id = p_external and subject = p_subject))
        order by subject, external_id
    loop
        perform kazsocial_note_deletion(
            p_tenant, p_to, said.external_id, said.subject, said.kind,
            said.platform_at, said.platform_at);
        if said.lifted_at is not null then
            update conv_network_deletions set lifted_at = greatest(said.lifted_at, network_at)
                where tenant_id = p_tenant and account_id = p_to
                  and external_id = said.external_id and subject = said.subject
                  and lifted_at is null;
        end if;
    end loop;
end;
$$;

create function kazsocial_deletion_follows()
    returns trigger
    language plpgsql
    as $$
declare
    other uuid;
begin
    for other in
        select sibling from kazsocial_connections(NEW.tenant_id, NEW.account_id) as sibling
        where sibling <> NEW.account_id
    loop
        perform kazsocial_carry_deletions(
            NEW.tenant_id, NEW.account_id, other, NEW.external_id, NEW.subject);
    end loop;
    return NEW;
end;
$$;

create trigger conv_network_deletions_follow
    after insert or update of kind, lifted_at, platform_at on conv_network_deletions
    for each row when (NEW.platform_at is not null)
    execute function kazsocial_deletion_follows();

-- THE ONE WRITE OF AN EDIT'S RECORD: ids, the author and the time of the latest
-- edit, no word. From a report, a carry or a follow. The later time wins. It
-- expires after 30 days, except while the message is stored on a connection of
-- the platform account: how long a platform can deliver an original again is
-- not known.
-- Three ids of 1,000 bytes each are more than an index entry holds, so the key
-- is made of their digests.
alter table conv_edit_ids drop constraint conv_edit_ids_one;
create unique index conv_edit_ids_one on conv_edit_ids (
    tenant_id, account_id, md5(edit_external_id), md5(external_id), md5(external_user_id));

create function kazsocial_keep_edit(
    p_tenant uuid, p_account uuid, p_edit text, p_external text, p_author text,
    p_edited_at timestamptz, p_seen timestamptz)
    returns void
    language sql
    as $$
    insert into conv_edit_ids as held
        (tenant_id, account_id, edit_external_id, external_id, external_user_id,
         edited_at, created_at)
        values (p_tenant, p_account, p_edit, p_external, p_author, p_edited_at, p_seen)
        on conflict (tenant_id, account_id, md5(edit_external_id), md5(external_id),
                     md5(external_user_id))
        do update set
            edited_at = greatest(held.edited_at, excluded.edited_at),
            created_at = greatest(held.created_at, excluded.created_at)
        where held.edited_at is distinct from greatest(held.edited_at, excluded.edited_at)
           or held.created_at < excluded.created_at
$$;

-- Whether a record is still kept (the rule above).
create function kazsocial_edit_kept(
    p_tenant uuid, p_account uuid, p_external text, p_seen timestamptz)
    returns boolean
    language sql
    stable
    as $$
    select p_seen >= now() - interval '30 days' or exists (
        select 1 from conv_interactions i
        where i.tenant_id = p_tenant and i.external_id = p_external
          and i.account_id in (select kazsocial_connections(p_tenant, p_account)))
$$;

-- As 0048, by that rule.
create or replace function kazsocial_withdrawn_before_stored()
    returns trigger
    language plpgsql
    as $$
declare
    v_at timestamptz;
begin
    -- A record with no author is of a stored message that had none.
    select max(e.edited_at) into v_at from conv_edit_ids e
        where e.tenant_id = NEW.tenant_id and e.account_id = NEW.account_id
          and e.external_id = NEW.external_id
          and (e.external_user_id = '' or e.external_user_id = (
              select p.external_user_id from conv_people p
              where p.tenant_id = NEW.tenant_id and p.id = NEW.person_id))
          and kazsocial_edit_kept(e.tenant_id, e.account_id, e.external_id, e.created_at);
    if v_at is not null and (NEW.edited_at is null or NEW.edited_at < v_at) then
        NEW.text := '';
        NEW.text_digest := null;
        NEW.text_expires_at := null;
        NEW.edited_at := v_at;
    end if;
    return NEW;
end;
$$;

-- One learned on a closed row follows to the open one, as a deletion does.
create function kazsocial_edit_follows()
    returns trigger
    language plpgsql
    as $$
declare
    other uuid;
begin
    if not kazsocial_account_closed(NEW.tenant_id, NEW.account_id) then
        return NEW;
    end if;
    for other in
        select sibling from kazsocial_connections(NEW.tenant_id, NEW.account_id) as sibling
        where sibling <> NEW.account_id
          and not kazsocial_account_closed(NEW.tenant_id, sibling)
    loop
        -- The writer of the record holds the message's lock: it serves here too.
        perform kazsocial_keep_edit(
            NEW.tenant_id, other, NEW.edit_external_id, NEW.external_id,
            NEW.external_user_id, NEW.edited_at, NEW.created_at);
        -- The older words stored there go, not only those still to come.
        perform kazsocial_withdraw_words(i.tenant_id, i.id, NEW.edited_at)
            from conv_interactions i
            where i.tenant_id = NEW.tenant_id and i.account_id = other
              and i.external_id = NEW.external_id and i.deleted_on_network_at is null
              and (i.edited_at is null or i.edited_at < NEW.edited_at)
              and (NEW.external_user_id = '' or exists (
                  select 1 from conv_people p
                  where p.tenant_id = i.tenant_id and p.id = i.person_id
                    and p.external_user_id = NEW.external_user_id));
    end loop;
    return NEW;
end;
$$;

create trigger conv_edit_ids_follow
    after insert or update of edited_at on conv_edit_ids
    for each row when (NEW.edited_at is not null)
    execute function kazsocial_edit_follows();

create function kazsocial_new_connection()
    returns trigger
    language plpgsql
    as $$
declare
    earlier record;
begin
    -- Before the first lookup: two connections of one platform account are not
    -- made at once, nor one while another is closed.
    perform kazsocial_hold_platform(NEW.tenant_id, NEW.network, NEW.external_id);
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
        limit 1
        -- One that is leaving its address is waited for: its route goes with it.
        for share;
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
        -- The deletions first: a person carried next is guarded by them.
        perform kazsocial_carry_deletions(NEW.tenant_id, earlier, NEW.id, null, null);
        perform kazsocial_carry_stops(NEW.tenant_id, earlier, NEW.id, null);
        -- An edit still waiting for its message too, with its author and time
        -- (0048): the words it took back are not stored by the new connection.
        perform kazsocial_keep_edit(
            NEW.tenant_id, NEW.id, e.edit_external_id, e.external_id, e.external_user_id,
            e.edited_at, e.created_at)
            from conv_edit_ids e
            where e.tenant_id = NEW.tenant_id and e.account_id = earlier;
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
    closed timestamptz;
    other uuid;
begin
    select withdrawn_at into closed from conv_accounts
        where tenant_id = NEW.tenant_id and id = NEW.account_id
        for key share;
    if closed is null then
        return NEW;
    end if;
    for other in
        select a.id from conv_accounts a
        where a.tenant_id = NEW.tenant_id and a.withdrawn_at is null
          and a.id in (select kazsocial_connections(NEW.tenant_id, NEW.account_id))
    loop
        perform kazsocial_carry_stops(
            NEW.tenant_id, NEW.account_id, other, NEW.external_user_id);
    end loop;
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
        ) or kazsocial_platform_noted(p_tenant, i.account_id, null) then 'closed'
        when kazsocial_platform_noted(p_tenant, i.account_id, i.id) then 'deleted'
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
                    and p.account_id in (
                        select kazsocial_connections(r.tenant_id, r.account_id))
                    and p.external_user_id = r.external_user_id
                join conv_publications o on o.tenant_id = r.tenant_id
                    and o.account_id in (
                        select kazsocial_connections(r.tenant_id, r.account_id))
                    and o.id = any (r.candidates)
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
    v_id text := kazsocial_platform_id(p_external);
    v_external text := kazsocial_platform_id(p_external);
begin
    select id into v_target from conv_publications
        where tenant_id = p_tenant and effect_id = p_effect and account_id = p_account
          and state <> 'deleted'
          and kazsocial_hold_publication(
              p_tenant, p_account, v_id, p_state = 'published')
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
              and external_id = v_id and id <> v_target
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

-- As 0037 and 0040, for a post of any connection of the platform account: the
-- request is kept on the row that heard it, and applied there.
create or replace function kazsocial_apply_early_opt_out()
    returns trigger
    language plpgsql
    as $$
declare
    asked record;
begin
    perform kazsocial_hold_external(NEW.tenant_id, NEW.account_id, NEW.external_id);
    for asked in
        delete from conv_opt_out_reports
            where tenant_id = NEW.tenant_id
              and account_id in (
                  select kazsocial_connections(NEW.tenant_id, NEW.account_id))
              and external_id = NEW.external_id
            returning account_id, external_user_id, reported_at
    loop
        continue when asked.reported_at < now() - interval '30 days';
        insert into conv_people (id, tenant_id, account_id, network, external_user_id,
                                 handle, display_name, tags, first_seen, last_seen)
            select gen_random_uuid(), NEW.tenant_id, asked.account_id, a.network,
                   asked.external_user_id, '', '', array['never_reply'],
                   asked.reported_at, asked.reported_at
            from conv_accounts a
            where a.tenant_id = NEW.tenant_id and a.id = asked.account_id
            on conflict (tenant_id, account_id, external_user_id) do update
                set tags = array_append(conv_people.tags, 'never_reply')
                where not ('never_reply' = any (conv_people.tags));
    end loop;
    return NEW;
end;
$$;

create or replace function kazsocial_apply_opt_out_without_id()
    returns trigger
    language plpgsql
    as $$
declare
    asked record;
begin
    perform kazsocial_hold_external(NEW.tenant_id, NEW.account_id, '');
    for asked in
        delete from conv_opt_out_reports
            where tenant_id = NEW.tenant_id
              and account_id in (
                  select kazsocial_connections(NEW.tenant_id, NEW.account_id))
              and NEW.id = any (candidates)
            returning account_id, external_user_id, reported_at
    loop
        continue when asked.reported_at < now() - interval '30 days';
        insert into conv_people (id, tenant_id, account_id, network, external_user_id,
                                 handle, display_name, tags, first_seen, last_seen)
            select gen_random_uuid(), NEW.tenant_id, asked.account_id, a.network,
                   asked.external_user_id, '', '', array['never_reply'],
                   asked.reported_at, asked.reported_at
            from conv_accounts a
            where a.tenant_id = NEW.tenant_id and a.id = asked.account_id
            on conflict (tenant_id, account_id, external_user_id) do update
                set tags = array_append(conv_people.tags, 'never_reply')
                where not ('never_reply' = any (conv_people.tags));
    end loop;
    return NEW;
end;
$$;

-- As 0032, with the report of any connection.
create or replace function kazsocial_publication_reports()
    returns trigger
    language plpgsql
    as $$
declare
    told text;
begin
    if TG_OP = 'UPDATE' then
        if OLD.state = 'deleted' then
            NEW.state := 'deleted';
        end if;
        if OLD.delivery_failed_at is not null then
            NEW.delivery_failed_at := OLD.delivery_failed_at;
            if NEW.state not in ('failed', 'deleted') then
                NEW.state := 'failed';
                NEW.detail := OLD.detail;
                NEW.published_at := OLD.published_at;
            end if;
            return NEW;
        end if;
        if NEW.external_id is not distinct from OLD.external_id then
            return NEW;
        end if;
    end if;
    if NEW.external_id is null or NEW.state = 'deleted' then
        return NEW;
    end if;
    perform kazsocial_hold_external(NEW.tenant_id, NEW.account_id, NEW.external_id);
    if exists (
        select 1 from conv_network_deletions
            where tenant_id = NEW.tenant_id and account_id = NEW.account_id
              and external_id = NEW.external_id and subject = 'content' and kind = 'deleted'
    ) then
        NEW.state := 'deleted';
        return NEW;
    end if;
    select reason into told from conv_delivery_reports
        where tenant_id = NEW.tenant_id
          and account_id in (select kazsocial_connections(NEW.tenant_id, NEW.account_id))
          and external_id = NEW.external_id
          and reported_at >= now() - interval '30 days'
        order by reported_at desc
        limit 1;
    if found then
        NEW.state := 'failed';
        NEW.delivery_failed_at := now();
        NEW.detail := kazsocial_delivery_reason(NEW.tenant_id, NEW.draft_id, told);
        update conv_delivery_reports set reason = ''
            where tenant_id = NEW.tenant_id
              and account_id in (select kazsocial_connections(NEW.tenant_id, NEW.account_id))
              and external_id = NEW.external_id;
    end if;
    return NEW;
end;
$$;

-- As 0022.
create or replace function kazsocial_apply_delivery_report()
    returns trigger
    language plpgsql
    as $$
begin
    perform kazsocial_hold_external(NEW.tenant_id, NEW.account_id, NEW.external_id);
    update conv_publications
        set state = 'failed', delivery_failed_at = now(),
            detail = kazsocial_delivery_reason(tenant_id, draft_id, NEW.reason)
        where tenant_id = NEW.tenant_id
          and account_id in (select kazsocial_connections(NEW.tenant_id, NEW.account_id))
          and external_id = NEW.external_id and delivery_failed_at is null
          and state in ('pending', 'published', 'outcome_unknown');
    if found then
        update conv_delivery_reports set reason = ''
            where tenant_id = NEW.tenant_id and id = NEW.id;
    end if;
    return NEW;
end;
$$;

-- Work cancelled because a reservation held its message (flows) becomes due
-- again when that reservation is released.
create function kazsocial_requeue_answered(p_tenant uuid, p_post_key text)
    returns void
    language sql
    as $$
    update conv_intake_work w
        set status = 'pending', next_attempt_at = null, last_error = null, attempts = 0
        from conv_interactions i
        join conv_accounts a on a.tenant_id = i.tenant_id and a.id = i.account_id
        where w.tenant_id = p_tenant and w.status = 'cancelled'
          and w.last_error = 'answered on an earlier connection'
          and i.tenant_id = w.tenant_id and i.id = w.interaction_id
          and i.deleted_on_network_at is null and a.withdrawn_at is null
          and kazsocial_answer_key(w.tenant_id, w.interaction_id) = p_post_key
$$;
