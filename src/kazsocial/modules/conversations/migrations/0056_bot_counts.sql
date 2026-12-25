-- 0056_bot_counts: what the bot check counts about one sender to one account.
-- Read only, row security applies, and nothing is stored about the person.

-- A published answer "reaches" a sender when its draft answers one of their
-- messages, or it went into a private conversation they write in.
create function kazsocial_bot_counts(
    p_tenant uuid, p_account uuid, p_external text, p_since timestamptz)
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
          and coalesce(p.published_at, p.created_at) >= p_since - interval '1 minute')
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
        (select count(*) from ours o
         where o.sent_at >= p_since and exists (
            select 1 from said s
            where s.id = o.in_reply_to_id
               or (s.visibility = 'private' and s.conversation_id = o.conversation_id)));
$$;

-- The sender's own recent words, to find the same message sent again and again.
create function kazsocial_bot_texts(
    p_tenant uuid, p_account uuid, p_external text, p_since timestamptz)
    returns setof text
    language sql
    stable
    as $$
    select i.text from conv_interactions i
    join conv_people s on s.tenant_id = i.tenant_id and s.id = i.person_id
    where i.tenant_id = p_tenant and i.account_id = p_account
      and s.account_id = p_account and s.external_user_id = p_external
      and i.occurred_at >= p_since and i.deleted_on_network_at is null and i.text <> ''
      and (i.text_expires_at is null or i.text_expires_at > now())
    order by i.occurred_at desc
    limit 50;
$$;
