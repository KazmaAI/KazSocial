-- 0002_allowed_sites: a list of domains may say "allow": the sites whose links pass
-- the link check. Words and accounts cannot be allowed past another list.
alter table blocklists drop constraint blocklists_action_check;
alter table blocklists add constraint blocklists_action_check
    check (action in ('block', 'review', 'ignore', 'allow'));
alter table blocklists add constraint blocklists_allow_domains_check
    check (action <> 'allow' or kind = 'domains');
