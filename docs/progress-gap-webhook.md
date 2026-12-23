# Gaps B, C, G and F: a network's webhook, challenges, approvals and templates

## B. A network's webhook had no way in

**What was wrong.** Only `Host.webhook`, which wants an account the caller has
no way to find. It returned 0 for a forged and for an accepted delivery, and one
body naming two accounts was refused whole.

**What holds now.** `Host.open_webhook` makes a key once; only its digest is
kept (`conv_accounts.webhook_path_hash`, and a `network_webhook` tenant route).
`Host.join_webhook` and `Host.close_webhook` change who it serves.
`Host.receive_webhook(key, method, query, headers, body)` answers 200, 401 or
503. Each account's own secret must sign the body for an item to reach it. An
item naming another account, or one switched off, is dropped and counted.

Changed test: `test_platform_schema.py` now reads the `tenant_routes.kind` check
that is in force (storage 0007 replaces it). The assertion is the same.

**Not done.** No web server. An organisation that is suspended is answered 401,
as a staff channel's is, so a platform may stop delivering and its deletions
made meanwhile are not reported again by this path.
