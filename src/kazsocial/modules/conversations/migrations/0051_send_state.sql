-- 0051_send_state: what of the account, the draft and the thread ends a send,
-- as functions the last question before a send reads them through.

-- Whether a private send may still go, by the database's clock. A template must
-- be approved and say these words. Without one the account's window decides:
-- p_no_window is the platform saying it has none, which a timed account
-- overrules.
create function kazsocial_private_open(
    p_tenant uuid, p_account uuid, p_thread uuid, p_template uuid, p_text text,
    p_no_window boolean)
    returns boolean
    language sql
    stable
    as $$
    select exists (
        select 1 from conv_accounts a
        left join conv_threads t on t.tenant_id = a.tenant_id and t.id = p_thread
        where a.tenant_id = p_tenant and a.id = p_account
          and case
              when p_template is not null
                  then kazsocial_template_send_allowed(p_tenant, p_account, p_template, p_text)
              else kazsocial_private_send_allowed(
                  t.reply_window_ends_at, null, clock_timestamp(),
                  case when p_no_window and a.reply_window <> 'timed' then 'none'
                       else a.reply_window end)
          end)
$$;

-- '' while the account is connected and the version is the draft's current one.
create function kazsocial_account_stops(
    p_tenant uuid, p_account uuid, p_draft uuid, p_version integer)
    returns text
    language sql
    stable
    as $$
    select case
        when a.id is null or a.withdrawn_at is not null or a.status = 'disconnected'
            then 'disconnected'
        when a.status = 'needs_reauth' then 'signed_out'
        when a.status <> 'connected' then 'not_connected'
        when kazsocial_draft_version(p_tenant, p_draft) is distinct from p_version
            then 'draft_changed'
        else ''
    end
    from (select 1) as here
    left join conv_accounts a on a.tenant_id = p_tenant and a.id = p_account;
$$;
