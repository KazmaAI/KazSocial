-- 0060_turns: the bound of turns with one sender counts messages that are still
-- waiting, and a person may let one conversation go on.

alter table conv_threads add column turns_allowed_at timestamptz;

drop function kazsocial_bot_counts(uuid, uuid, text, timestamptz);

-- "turns" is the answers that reach the sender, plus the messages that arrived
-- after the last of them, all but the one that would be answered next. In a
-- conversation a person let go on, only its own turns since then count.
-- Elsewhere a conversation's turns before its "go on" are forgotten.
create function kazsocial_bot_counts(
    p_tenant uuid, p_account uuid, p_external text, p_since timestamptz, p_interaction uuid)
    returns table (labelled boolean, own_account boolean, fast_answers bigint, turns bigint)
    language sql
    stable
    as $$
    with sender as (
        select id, suspected_bot from conv_people
        where tenant_id = p_tenant and account_id = p_account and external_user_id = p_external),
    said as (
        select id, visibility, conversation_id, in_reply_to_external_id, occurred_at
        from conv_interactions
        where tenant_id = p_tenant and account_id = p_account
          and person_id in (select id from sender)),
    ours as (
        select p.id, p.external_id, p.state, coalesce(p.published_at, p.created_at) as sent_at,
               d.in_reply_to_id, d.conversation_id
        from conv_publications p
        left join conv_drafts d on d.tenant_id = p.tenant_id and d.id = p.draft_id
        where p.tenant_id = p_tenant and p.account_id = p_account and p.state <> 'failed'
          and coalesce(p.published_at, p.created_at) >= p_since - interval '1 minute'),
    reached as (
        select o.sent_at, answered.conversation_id
        from ours o
        cross join lateral (
            select s.conversation_id from said s
            where s.id = o.in_reply_to_id
               or (s.visibility = 'private' and s.conversation_id = o.conversation_id)
            limit 1) answered),
    here as (
        select t.id, t.turns_allowed_at
        from conv_interactions i
        join conv_threads t on t.tenant_id = i.tenant_id and t.id = i.conversation_id
        where i.tenant_id = p_tenant and i.id = p_interaction
          and t.turns_allowed_at is not null),
    turned as (
        select 'ours' as side, r.sent_at as at, r.conversation_id from reached r
        where r.sent_at >= p_since
        union all
        select 'theirs', s.occurred_at, s.conversation_id from said s
        where s.occurred_at >= p_since
          and s.occurred_at > coalesce((select max(r.sent_at) from reached r), '-infinity')),
    counted as (
        select u.side from turned u
        left join conv_threads t on t.tenant_id = p_tenant and t.id = u.conversation_id
        where case when exists (select 1 from here)
            then u.conversation_id = (select id from here)
                 and u.at > (select turns_allowed_at from here)
            else u.at > coalesce(t.turns_allowed_at, '-infinity') end)
    select
        exists (select 1 from sender where suspected_bot),
        exists (
            select 1 from conv_accounts a
            join conv_accounts mine on mine.tenant_id = a.tenant_id and mine.id = p_account
            where a.tenant_id = p_tenant and a.network = mine.network
              and a.external_id = p_external),
        (select count(*) from said s
         where s.occurred_at >= p_since and exists (
            select 1 from ours o
            where o.state <> 'pending'
              and s.occurred_at between o.sent_at - interval '1 second' and o.sent_at + interval '1 second'
              and (s.in_reply_to_external_id = o.external_id
                   or (s.visibility = 'private' and s.conversation_id = o.conversation_id)))),
        (select count(*) filter (where side = 'ours')
                + greatest(count(*) filter (where side = 'theirs') - 1, 0)
         from counted);
$$;
