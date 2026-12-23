-- 0007_network_webhook_route: a network webhook's key routes to its organisation.
--
-- The key is the digest of the secret path of one webhook address, as the
-- staff channels' is.

alter table tenant_routes drop constraint tenant_routes_kind_check;
alter table tenant_routes add constraint tenant_routes_kind_check check (kind in (
    'network_user_id', 'network_auth_state', 'chat_app', 'channel_webhook',
    'network_webhook', 'webhook_endpoint', 'api_key_prefix', 'scim_token_prefix',
    'oauth_client', 'sso_connection', 'email_domain', 'billing_customer', 'invitation'));
