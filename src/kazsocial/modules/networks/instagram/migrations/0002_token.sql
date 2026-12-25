-- The vault reference of the Page access token. The token stays in the vault.
alter table instagram_account_details add column token_ref uuid;
