-- 0002_rules_cap: the private-text cap does not answer an interval when the
-- rules were not installed. The write is refused. The 30-day floor stays
-- once the rules are present.

drop function kazmax_private_text_max_age(uuid);

create function kazmax_private_text_max_age(p_tenant uuid)
    returns interval
    language plpgsql
    stable
    as $$
begin
    perform kazmax_require_rules();
    return make_interval(days => least(30, coalesce(
        kazmax_tenant_setting_int(p_tenant, 'conversations.private_text.max_days'),
        30)));
end;
$$;
