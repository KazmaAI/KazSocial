-- 0026_webhook_challenge: the secret a platform's challenge is compared with.
--
-- Only a reference, as the signing secret is. The value stays in the vault.

alter table conv_accounts add column webhook_challenge_ref uuid;
