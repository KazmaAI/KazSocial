-- 0016_webhook_secret: each account's webhook signing secret.
--
-- Only a reference. The value stays in the vault.

alter table conv_accounts add column webhook_secret_ref uuid;
