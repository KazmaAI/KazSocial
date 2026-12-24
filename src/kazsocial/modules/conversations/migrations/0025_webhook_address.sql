-- 0025_webhook_address: which webhook address an account is served by.
--
-- The digest of the address's key. The key itself is never stored. Accounts of
-- one organisation on one platform may share an address.

alter table conv_accounts add column webhook_path_hash bytea;
create index conv_accounts_webhook_idx on conv_accounts (tenant_id, webhook_path_hash)
    where webhook_path_hash is not null;
