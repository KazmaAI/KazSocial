-- The vault reference of one account's access token. A uuid, never the token.
alter table whatsapp_account_details add column access_token_ref uuid;
