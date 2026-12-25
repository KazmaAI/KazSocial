# Routes with no handler

Written by `scripts/route_gaps.py --write`. Each answers 501 in English and Arabic with its option id, and no screen offers a button for one.

640 of 929 routes.

## a2a

Not built: nothing behind it does this yet.

- `GET /v1/a2a/agent-card`
- `POST /v1/a2a`

## access-reviews

Not built: nothing behind it does this yet.

- `GET /v1/access-reviews`
- `GET /v1/access-reviews/{id}`
- `POST /v1/access-reviews`
- `POST /v1/access-reviews/{id}/close`
- `GET /v1/access-reviews/{review_id}/items`
- `GET /v1/access-reviews/{review_id}/items/{id}`
- `POST /v1/access-reviews/{review_id}/items/{id}/keep`
- `POST /v1/access-reviews/{review_id}/items/{id}/revoke`

## agent

Not built: nothing behind it does this yet.

- `GET /v1/agent/runs`
- `GET /v1/agent/runs/{id}`
- `POST /v1/agent/runs`
- `POST /v1/agent/runs/{id}/cancel`
- `GET /v1/agent/runs/{run_id}/steps`
- `GET /v1/agent/runs/{run_id}/steps/{id}`
- `GET /v1/agent/runs/{run_id}/tool-calls`
- `GET /v1/agent/runs/{run_id}/tool-calls/{id}`
- `GET /v1/agent/mcp-servers`
- `GET /v1/agent/mcp-servers/{id}`
- `POST /v1/agent/mcp-servers`
- `PATCH /v1/agent/mcp-servers/{id}`
- `DELETE /v1/agent/mcp-servers/{id}`
- `POST /v1/agent/mcp-servers/{id}/test`

## analytics

Not built: nothing behind it does this yet.

- `POST /v1/analytics/query`

## approval-requests

Only asking, deciding and editing the text are built.

- `POST /v1/approval-requests/{id}/request-changes`
- `POST /v1/approval-requests/{id}/edit-and-approve`
- `POST /v1/approval-requests/{id}/cancel`
- `POST /v1/approval-requests/{id}/escalate`
- `POST /v1/approval-requests/{id}/override`
- `GET /v1/approval-requests/{id}/approvers`
- `POST /v1/approval-requests/decide-by-link`
- `GET /v1/approval-requests/{request_id}/decisions`
- `GET /v1/approval-requests/{request_id}/decisions/{id}`

## audience

Not built: nothing behind it does this yet.

- `GET /v1/audience`
- `GET /v1/audience/{id}`
- `PATCH /v1/audience/{id}`
- `GET /v1/audience/{id}/export`
- `POST /v1/audience/{id}/forget`
- `GET /v1/audience/{person_id}/handles`
- `GET /v1/audience/{person_id}/handles/{id}`
- `GET /v1/audience/{person_id}/notes`
- `GET /v1/audience/{person_id}/notes/{id}`
- `POST /v1/audience/{person_id}/notes`
- `PATCH /v1/audience/{person_id}/notes/{id}`
- `DELETE /v1/audience/{person_id}/notes/{id}`

## audit-log

The log is listed; reading one line has no handler.

- `GET /v1/audit-log/{id}`

## auth

Only the password, second step, reset and organisation switch are built.

- `POST /v1/auth/discover`
- `POST /v1/auth/sign-up`
- `POST /v1/auth/verify-email`
- `POST /v1/auth/magic-link`
- `POST /v1/auth/magic-link/redeem`
- `POST /v1/auth/code`
- `POST /v1/auth/code/verify`
- `POST /v1/auth/passkey/options`
- `POST /v1/auth/passkey`
- `GET /v1/auth/sso/{connection_id}/start`
- `GET /v1/auth/sso/{connection_id}/callback`
- `POST /v1/auth/sso/{connection_id}/callback`
- `GET /v1/auth/sso/{connection_id}/poll`
- `POST /v1/auth/sso/{connection_id}/logout`
- `POST /v1/auth/directory/{connection_id}`
- `POST /v1/auth/human-check`
- `POST /v1/auth/emergency-access`
- `POST /v1/auth/emergency-access/close`
- `POST /v1/auth/impersonate`
- `POST /v1/auth/impersonate/end`

## authz

AuthzService answers check and explain; no handler; four-eyes rules are not built.

- `POST /v1/authz/check`
- `POST /v1/authz/explain`
- `GET /v1/authz/four-eyes-rules`
- `PUT /v1/authz/four-eyes-rules`

## backups

Not built: nothing behind it does this yet.

- `GET /v1/backups`
- `GET /v1/backups/{id}`
- `POST /v1/backups`
- `POST /v1/backups/{id}/restore`
- `POST /v1/backups/drill`

## batch

Not built: nothing behind it does this yet.

- `POST /v1/batch`

## blocklists

Not built: nothing behind it does this yet.

- `PATCH /v1/blocklists/{blocklist_id}/entries/{id}`
- `POST /v1/blocklists/{blocklist_id}/entries/import`

## bookmarks

Not built: nothing behind it does this yet.

- `GET /v1/bookmarks`
- `POST /v1/bookmarks`
- `DELETE /v1/bookmarks/{id}`

## calendars

Not built: nothing behind it does this yet.

- `GET /v1/calendars`
- `GET /v1/calendars/{id}`
- `POST /v1/calendars`
- `PATCH /v1/calendars/{id}`
- `DELETE /v1/calendars/{id}`
- `GET /v1/calendars/{calendar_id}/days`
- `GET /v1/calendars/{calendar_id}/days/{id}`
- `POST /v1/calendars/{calendar_id}/days`
- `PATCH /v1/calendars/{calendar_id}/days/{id}`
- `DELETE /v1/calendars/{calendar_id}/days/{id}`
- `POST /v1/calendars/{calendar_id}/days/import`

## campaigns

Not built: nothing behind it does this yet.

- `GET /v1/campaigns`
- `GET /v1/campaigns/{id}`
- `POST /v1/campaigns`
- `PATCH /v1/campaigns/{id}`
- `DELETE /v1/campaigns/{id}`
- `POST /v1/campaigns/{id}/launch`
- `POST /v1/campaigns/{id}/pause`
- `POST /v1/campaigns/{id}/finish`
- `GET /v1/campaigns/{campaign_id}/items`
- `GET /v1/campaigns/{campaign_id}/items/{id}`
- `POST /v1/campaigns/{campaign_id}/items`
- `PATCH /v1/campaigns/{campaign_id}/items/{id}`
- `DELETE /v1/campaigns/{campaign_id}/items/{id}`

## channel-links

Not built: nothing behind it does this yet.

- `GET /v1/channel-links/{id}`

## channel-messages

Not built: nothing behind it does this yet.

- `GET /v1/channel-messages`
- `GET /v1/channel-messages/{id}`

## channel-outbox

Not built: nothing behind it does this yet.

- `GET /v1/channel-outbox`
- `GET /v1/channel-outbox/{id}`
- `POST /v1/channel-outbox/{id}/retry`
- `POST /v1/channel-outbox/{id}/resolve`

## channels

ChannelService can do part of it; no handler.

- `PATCH /v1/channels/{id}`
- `POST /v1/channels/{id}/register-commands`

## community-notes

Not built: nothing behind it does this yet.

- `GET /v1/community-notes`
- `GET /v1/community-notes/{id}`
- `POST /v1/community-notes`

## crisis-modes

Not built: nothing behind it does this yet.

- `GET /v1/crisis-modes`
- `POST /v1/crisis-modes`
- `PATCH /v1/crisis-modes/{id}`
- `DELETE /v1/crisis-modes/{id}`

## dead-letters

Not built: nothing behind it does this yet.

- `GET /v1/dead-letters`
- `GET /v1/dead-letters/{id}`
- `DELETE /v1/dead-letters/{id}`
- `POST /v1/dead-letters/{id}/replay`

## decisions

Not built: nothing behind it does this yet.

- `GET /v1/decisions`
- `GET /v1/decisions/{id}`

## delegations

Not built: nothing behind it does this yet.

- `GET /v1/delegations`
- `GET /v1/delegations/{id}`
- `POST /v1/delegations`
- `PATCH /v1/delegations/{id}`
- `DELETE /v1/delegations/{id}`

## dm-conversations

Not built: nothing behind it does this yet.

- `POST /v1/dm-conversations/{id}/assign`
- `GET /v1/dm-conversations/{conversation_id}/events/{id}`
- `POST /v1/dm-conversations/{conversation_id}/events`

## domains

Not built: nothing behind it does this yet.

- `GET /v1/domains`
- `GET /v1/domains/{id}`
- `POST /v1/domains`
- `PATCH /v1/domains/{id}`
- `DELETE /v1/domains/{id}`
- `POST /v1/domains/{id}/verify`

## drafts

DraftService schedules and unschedules, no handler; comments, redraft and publish from the web are not built.

- `POST /v1/drafts/{id}/publish`
- `POST /v1/drafts/{id}/schedule`
- `POST /v1/drafts/{id}/unschedule`
- `POST /v1/drafts/{id}/redraft`
- `GET /v1/drafts/{id}/preview`
- `POST /v1/drafts/{draft_id}/versions/{id}/restore`
- `GET /v1/drafts/{draft_id}/versions/{id}/diff`
- `GET /v1/drafts/{draft_id}/comments`
- `GET /v1/drafts/{draft_id}/comments/{id}`
- `POST /v1/drafts/{draft_id}/comments`
- `PATCH /v1/drafts/{draft_id}/comments/{id}`
- `DELETE /v1/drafts/{draft_id}/comments/{id}`
- `POST /v1/drafts/{draft_id}/comments/{id}/resolve`
- `POST /v1/drafts/{draft_id}/comments/{id}/reopen`

## effects

Not built: nothing behind it does this yet.

- `GET /v1/effects`
- `GET /v1/effects/{id}`
- `POST /v1/effects/{id}/resolve`

## elevations

Not built: nothing behind it does this yet.

- `GET /v1/elevations`
- `GET /v1/elevations/{id}`
- `POST /v1/elevations`
- `POST /v1/elevations/{id}/approve`
- `POST /v1/elevations/{id}/deny`
- `POST /v1/elevations/{id}/end`

## encryption-keys

Not built: nothing behind it does this yet.

- `GET /v1/encryption-keys`
- `GET /v1/encryption-keys/{id}`
- `POST /v1/encryption-keys/rotate`

## engagement-rules

Not built: nothing behind it does this yet.

- `GET /v1/engagement-rules`
- `DELETE /v1/engagement-rules/{id}`

## escalation-rules

Not built: nothing behind it does this yet.

- `GET /v1/escalation-rules`
- `GET /v1/escalation-rules/{id}`
- `POST /v1/escalation-rules`
- `PATCH /v1/escalation-rules/{id}`
- `DELETE /v1/escalation-rules/{id}`

## escalations

Not built: nothing behind it does this yet.

- `PATCH /v1/escalations/{id}`

## evals

Not built: nothing behind it does this yet.

- `GET /v1/evals/suites`
- `GET /v1/evals/suites/{id}`
- `POST /v1/evals/suites`
- `PATCH /v1/evals/suites/{id}`
- `DELETE /v1/evals/suites/{id}`
- `GET /v1/evals/suites/{suite_id}/cases`
- `GET /v1/evals/suites/{suite_id}/cases/{id}`
- `POST /v1/evals/suites/{suite_id}/cases`
- `PATCH /v1/evals/suites/{suite_id}/cases/{id}`
- `DELETE /v1/evals/suites/{suite_id}/cases/{id}`
- `GET /v1/evals/runs`
- `GET /v1/evals/runs/{id}`
- `POST /v1/evals/runs`
- `POST /v1/evals/runs/{id}/cancel`
- `GET /v1/evals/runs/{run_id}/results`
- `GET /v1/evals/runs/{run_id}/results/{id}`

## events

Not built: nothing behind it does this yet.

- `GET /v1/events`
- `GET /v1/events/{id}`
- `GET /v1/events/stream`
- `GET /v1/events/types`

## exports

Not built: nothing behind it does this yet.

- `POST /v1/exports`
- `GET /v1/exports/{id}`

## feature-flags

Not built: nothing behind it does this yet.

- `GET /v1/feature-flags`
- `GET /v1/feature-flags/{id}`
- `POST /v1/feature-flags`
- `PATCH /v1/feature-flags/{id}`
- `DELETE /v1/feature-flags/{id}`

## files

Not built: nothing behind it does this yet.

- `GET /v1/files`
- `GET /v1/files/{id}`
- `POST /v1/files`
- `DELETE /v1/files/{id}`
- `POST /v1/files/upload-url`
- `GET /v1/files/{id}/download-url`

## graphql

Not built: nothing behind it does this yet.

- `POST /v1/graphql`

## health

HealthService has the details; no handler for the deep check.

- `GET /v1/health/checks/deep`

## hooks

Not built: nothing behind it does this yet.

- `POST /v1/hooks/notifications/{medium}`
- `POST /v1/hooks/approvals/{bridge}`
- `POST /v1/hooks/plugins/{plugin_key}`

## i18n

Not built: nothing behind it does this yet.

- `GET /v1/i18n/{locale}`

## imports

Not built: nothing behind it does this yet.

- `POST /v1/imports`
- `GET /v1/imports/{id}`

## invitations

Join requests need a verified domain, and verifying one is not built.

- `GET /v1/invitations/{id}`
- `POST /v1/invitations/bulk`
- `GET /v1/invitations/join-requests`
- `POST /v1/invitations/join-requests/{request_id}/decide`

## invoices

Not built: nothing behind it does this yet.

- `GET /v1/invoices`
- `GET /v1/invoices/{id}`
- `GET /v1/invoices/{id}/pdf`

## jobs

Not built: nothing behind it does this yet.

- `GET /v1/jobs`
- `GET /v1/jobs/{id}`
- `POST /v1/jobs/{id}/retry`
- `POST /v1/jobs/{id}/cancel`
- `GET /v1/jobs/{job_id}/attempts`
- `GET /v1/jobs/{job_id}/attempts/{id}`

## kill-switches

What is stopped is listed; one switch and the history have no handler.

- `GET /v1/kill-switches/{id}`
- `GET /v1/kill-switches/history`

## knowledge

Documents and answers are kept; sources and reading their parts have no handler.

- `PATCH /v1/knowledge/documents/{id}`
- `GET /v1/knowledge/documents/{document_id}/versions/{id}`
- `GET /v1/knowledge/documents/{document_id}/chunks`
- `GET /v1/knowledge/documents/{document_id}/chunks/{id}`
- `GET /v1/knowledge/approved-answers/{id}`
- `PATCH /v1/knowledge/approved-answers/{id}`
- `GET /v1/knowledge/sources`
- `GET /v1/knowledge/sources/{id}`
- `POST /v1/knowledge/sources`
- `PATCH /v1/knowledge/sources/{id}`
- `DELETE /v1/knowledge/sources/{id}`
- `POST /v1/knowledge/sources/{id}/sync`
- `GET /v1/knowledge/sources/{source_id}/sync-runs`
- `GET /v1/knowledge/sources/{source_id}/sync-runs/{id}`

## likes

Not built: nothing behind it does this yet.

- `GET /v1/likes`
- `POST /v1/likes`
- `DELETE /v1/likes/{id}`

## mcp

Not built: nothing behind it does this yet.

- `POST /v1/mcp`

## me

Notifications and sessions work; email change, export, delete, passkeys, devices and push subscriptions have no handler.

- `POST /v1/me/email`
- `POST /v1/me/export`
- `POST /v1/me/delete`
- `GET /v1/me/passkeys`
- `POST /v1/me/passkeys/options`
- `POST /v1/me/passkeys`
- `DELETE /v1/me/passkeys/{credential_id}`
- `POST /v1/me/step-up`
- `GET /v1/me/devices`
- `DELETE /v1/me/devices/{device_id}`
- `GET /v1/me/delegations`
- `PUT /v1/me/away`
- `GET /v1/me/identities`
- `DELETE /v1/me/identities/{id}`
- `GET /v1/me/oauth-grants`
- `DELETE /v1/me/oauth-grants/{id}`
- `GET /v1/me/notifications/{id}`
- `GET /v1/me/notifications/unread-count`
- `GET /v1/me/push-subscriptions`
- `POST /v1/me/push-subscriptions`
- `DELETE /v1/me/push-subscriptions/{id}`

## members

Not built: nothing behind it does this yet.

- `GET /v1/members/{member_id}/sessions`
- `DELETE /v1/members/{member_id}/sessions/{id}`
- `POST /v1/members/{member_id}/sessions/revoke-all`

## memory

Not built: nothing behind it does this yet.

- `GET /v1/memory/episodes/{id}`
- `POST /v1/memory/facts`
- `GET /v1/memory/facts/{fact_id}/history/{id}`
- `GET /v1/memory/entities`
- `GET /v1/memory/entities/{id}`
- `PATCH /v1/memory/entities/{id}`
- `DELETE /v1/memory/entities/{id}`
- `POST /v1/memory/entities/{id}/merge`
- `GET /v1/memory/entity-links`
- `GET /v1/memory/entity-links/{id}`
- `POST /v1/memory/entity-links`
- `DELETE /v1/memory/entity-links/{id}`
- `GET /v1/memory/summaries`
- `GET /v1/memory/summaries/{id}`
- `GET /v1/memory/forget-ledger`
- `GET /v1/memory/forget-ledger/{id}`
- `GET /v1/memory/forget-ledger/search`
- `POST /v1/memory/forget-ledger/export`
- `GET /v1/memory/entity-merges`
- `GET /v1/memory/entity-merges/{id}`
- `POST /v1/memory/entity-merges/{id}/accept`
- `POST /v1/memory/entity-merges/{id}/reject`

## mentions

Not built: nothing behind it does this yet.

- `GET /v1/mentions`
- `POST /v1/mentions/{id}/assign`
- `POST /v1/mentions/{id}/quote-now`

## metrics

Not built: nothing behind it does this yet.

- `GET /v1/metrics/posts`
- `GET /v1/metrics/posts/{id}`
- `GET /v1/metrics/accounts`
- `GET /v1/metrics/accounts/{id}`

## models

Not built: nothing behind it does this yet.

- `GET /v1/models/usage/{id}`
- `GET /v1/models/spend-reservations`
- `GET /v1/models/spend-reservations/{id}`

## moderation

Not built: nothing behind it does this yet.

- `GET /v1/moderation/results`
- `GET /v1/moderation/results/{id}`
- `POST /v1/moderation/results/{id}/override`

## monitors

Not built: nothing behind it does this yet.

- `GET /v1/monitors`
- `GET /v1/monitors/{id}`
- `POST /v1/monitors`
- `PATCH /v1/monitors/{id}`
- `DELETE /v1/monitors/{id}`
- `POST /v1/monitors/{id}/pause`
- `POST /v1/monitors/{id}/resume`
- `GET /v1/monitors/{monitor_id}/matches`
- `GET /v1/monitors/{monitor_id}/matches/{id}`
- `POST /v1/monitors/{monitor_id}/matches/{id}/dismiss`
- `POST /v1/monitors/{monitor_id}/matches/{id}/to-inbox`

## notification-rules

Not built: nothing behind it does this yet.

- `GET /v1/notification-rules`
- `GET /v1/notification-rules/{id}`
- `POST /v1/notification-rules`
- `PATCH /v1/notification-rules/{id}`
- `DELETE /v1/notification-rules/{id}`
- `POST /v1/notification-rules/{id}/test`

## oauth

Not built: nothing behind it does this yet.

- `GET /v1/oauth/authorize`
- `POST /v1/oauth/consent`
- `POST /v1/oauth/token`
- `POST /v1/oauth/device`
- `POST /v1/oauth/device/approve`
- `POST /v1/oauth/introspect`
- `POST /v1/oauth/revoke`
- `POST /v1/oauth/register`
- `GET /v1/oauth/metadata`
- `GET /v1/oauth/jwks`

## oauth-apps

Not built: nothing behind it does this yet.

- `GET /v1/oauth-apps`
- `GET /v1/oauth-apps/{id}`
- `POST /v1/oauth-apps`
- `PATCH /v1/oauth-apps/{id}`
- `DELETE /v1/oauth-apps/{id}`
- `POST /v1/oauth-apps/{id}/rotate-secret`

## oauth-grants

Not built: nothing behind it does this yet.

- `GET /v1/oauth-grants`
- `GET /v1/oauth-grants/{id}`
- `DELETE /v1/oauth-grants/{id}`

## openapi.json

Not built: nothing behind it does this yet.

- `GET /v1/openapi.json`

## operations

Not built: nothing behind it does this yet.

- `GET /v1/operations/{id}`

## operator

Not built: nothing behind it does this yet.

- `GET /v1/operator/tenants`
- `GET /v1/operator/tenants/{id}`
- `POST /v1/operator/tenants`
- `DELETE /v1/operator/tenants/{id}`
- `POST /v1/operator/tenants/{id}/suspend`
- `POST /v1/operator/tenants/{id}/resume`
- `GET /v1/operator/plans`
- `GET /v1/operator/plans/{id}`
- `POST /v1/operator/plans`
- `PATCH /v1/operator/plans/{id}`
- `DELETE /v1/operator/plans/{id}`
- `GET /v1/operator/health`

## options

Not built: nothing behind it does this yet.

- `GET /v1/options`

## org-units

Not built: nothing behind it does this yet.

- `GET /v1/org-units`
- `GET /v1/org-units/{id}`
- `POST /v1/org-units`
- `PATCH /v1/org-units/{id}`
- `DELETE /v1/org-units/{id}`
- `POST /v1/org-units/{id}/move`
- `POST /v1/org-units/import`

## plans

Not built: nothing behind it does this yet.

- `GET /v1/plans`
- `GET /v1/plans/{id}`

## plugins

Not built: nothing behind it does this yet.

- `GET /v1/plugins`
- `GET /v1/plugins/{id}`
- `POST /v1/plugins`
- `PATCH /v1/plugins/{id}`
- `DELETE /v1/plugins/{id}`
- `POST /v1/plugins/{id}/enable`
- `POST /v1/plugins/{id}/disable`

## polls

Not built: nothing behind it does this yet.

- `GET /v1/polls`
- `GET /v1/polls/{id}`
- `POST /v1/polls`
- `PATCH /v1/polls/{id}`
- `DELETE /v1/polls/{id}`

## posting-caps

Not built: nothing behind it does this yet.

- `GET /v1/posting-caps`
- `DELETE /v1/posting-caps/{id}`

## privacy

Requests and holds work; processing records and breaches are not built.

- `DELETE /v1/privacy/retention-policies/{id}`
- `POST /v1/privacy/retention-policies/preview`
- `GET /v1/privacy/legal-holds/{id}`
- `GET /v1/privacy/consents`
- `GET /v1/privacy/consents/{id}`
- `POST /v1/privacy/consents/{id}/withdraw`
- `GET /v1/privacy/deletion-receipts/{id}`
- `GET /v1/privacy/processing-records`
- `GET /v1/privacy/processing-records/{id}`
- `POST /v1/privacy/processing-records`
- `PATCH /v1/privacy/processing-records/{id}`
- `DELETE /v1/privacy/processing-records/{id}`
- `GET /v1/privacy/processing-records/export`
- `GET /v1/privacy/breaches`
- `GET /v1/privacy/breaches/{id}`
- `POST /v1/privacy/breaches`
- `PATCH /v1/privacy/breaches/{id}`
- `POST /v1/privacy/breaches/{id}/notify-regulator`
- `POST /v1/privacy/breaches/{id}/notify-people`
- `POST /v1/privacy/breaches/{id}/close`

## prompts

PromptService can do part of it; no handler.

- `GET /v1/prompts`
- `GET /v1/prompts/{id}`
- `POST /v1/prompts`
- `PATCH /v1/prompts/{id}`
- `DELETE /v1/prompts/{id}`
- `GET /v1/prompts/{prompt_id}/versions`
- `GET /v1/prompts/{prompt_id}/versions/{id}`
- `POST /v1/prompts/{prompt_id}/versions`
- `POST /v1/prompts/{prompt_id}/versions/{id}/activate`

## publications

Not built: nothing behind it does this yet.

- `GET /v1/publications`
- `GET /v1/publications/{id}`
- `POST /v1/publications/{id}/delete-on-x`
- `POST /v1/publications/{id}/edit-on-x`
- `POST /v1/publications/{id}/check-outcome`

## reply-styles

Not built: nothing behind it does this yet.

- `GET /v1/reply-styles`
- `GET /v1/reply-styles/{id}`
- `POST /v1/reply-styles`
- `PATCH /v1/reply-styles/{id}`
- `DELETE /v1/reply-styles/{id}`

## reports

Not built: nothing behind it does this yet.

- `GET /v1/reports`
- `GET /v1/reports/{id}`
- `POST /v1/reports`
- `PATCH /v1/reports/{id}`
- `DELETE /v1/reports/{id}`
- `POST /v1/reports/{id}/run`
- `GET /v1/reports/{id}/export`
- `GET /v1/reports/{report_id}/schedules`
- `GET /v1/reports/{report_id}/schedules/{id}`
- `POST /v1/reports/{report_id}/schedules`
- `PATCH /v1/reports/{report_id}/schedules/{id}`
- `DELETE /v1/reports/{report_id}/schedules/{id}`

## role-grants

Not built: nothing behind it does this yet.

- `GET /v1/role-grants`
- `GET /v1/role-grants/{id}`
- `POST /v1/role-grants`
- `DELETE /v1/role-grants/{id}`

## saved-views

Not built: nothing behind it does this yet.

- `GET /v1/saved-views`
- `GET /v1/saved-views/{id}`
- `POST /v1/saved-views`
- `PATCH /v1/saved-views/{id}`
- `DELETE /v1/saved-views/{id}`

## schedules

Not built: nothing behind it does this yet.

- `GET /v1/schedules`
- `GET /v1/schedules/{id}`
- `POST /v1/schedules`
- `PATCH /v1/schedules/{id}`
- `DELETE /v1/schedules/{id}`
- `POST /v1/schedules/{id}/pause`
- `POST /v1/schedules/{id}/resume`
- `GET /v1/schedules/calendar`
- `GET /v1/schedules/{schedule_id}/slots`
- `GET /v1/schedules/{schedule_id}/slots/{id}`
- `POST /v1/schedules/{schedule_id}/slots`
- `PATCH /v1/schedules/{schedule_id}/slots/{id}`
- `DELETE /v1/schedules/{schedule_id}/slots/{id}`

## scim

Not built: nothing behind it does this yet.

- `GET /v1/scim/v2/ServiceProviderConfig`
- `GET /v1/scim/v2/ResourceTypes`
- `GET /v1/scim/v2/Schemas`
- `GET /v1/scim/v2/Users`
- `POST /v1/scim/v2/Users`
- `GET /v1/scim/v2/Users/{id}`
- `PUT /v1/scim/v2/Users/{id}`
- `PATCH /v1/scim/v2/Users/{id}`
- `DELETE /v1/scim/v2/Users/{id}`
- `GET /v1/scim/v2/Groups`
- `POST /v1/scim/v2/Groups`
- `GET /v1/scim/v2/Groups/{id}`
- `PUT /v1/scim/v2/Groups/{id}`
- `PATCH /v1/scim/v2/Groups/{id}`
- `DELETE /v1/scim/v2/Groups/{id}`
- `POST /v1/scim/v2/Bulk`

## scim-tokens

Not built: nothing behind it does this yet.

- `GET /v1/scim-tokens`
- `POST /v1/scim-tokens`
- `DELETE /v1/scim-tokens/{id}`

## search

Not built: nothing behind it does this yet.

- `GET /v1/search`

## secrets

Not built: nothing behind it does this yet.

- `GET /v1/secrets`
- `GET /v1/secrets/{id}`
- `POST /v1/secrets`
- `PATCH /v1/secrets/{id}`
- `DELETE /v1/secrets/{id}`
- `POST /v1/secrets/{id}/rotate`

## security

Only the second-step policy is built here.

- `GET /v1/security/ip-allowlists`
- `GET /v1/security/ip-allowlists/{id}`
- `POST /v1/security/ip-allowlists`
- `PATCH /v1/security/ip-allowlists/{id}`
- `DELETE /v1/security/ip-allowlists/{id}`
- `GET /v1/security/session-policy`
- `PATCH /v1/security/session-policy`
- `GET /v1/security/password-policy`
- `PATCH /v1/security/password-policy`
- `GET /v1/security/sign-in-methods`
- `PATCH /v1/security/sign-in-methods`
- `GET /v1/security/events`
- `GET /v1/security/events/{id}`
- `GET /v1/security/siem-destinations`
- `GET /v1/security/siem-destinations/{id}`
- `POST /v1/security/siem-destinations`
- `PATCH /v1/security/siem-destinations/{id}`
- `DELETE /v1/security/siem-destinations/{id}`
- `POST /v1/security/siem-destinations/{id}/test`
- `POST /v1/security/siem-destinations/{id}/pause`
- `POST /v1/security/siem-destinations/{id}/resume`

## separation-rules

Not built: nothing behind it does this yet.

- `GET /v1/separation-rules`
- `GET /v1/separation-rules/{id}`
- `POST /v1/separation-rules`
- `PATCH /v1/separation-rules/{id}`
- `DELETE /v1/separation-rules/{id}`
- `GET /v1/separation-rules/conflicts`

## service-accounts

Not built: nothing behind it does this yet.

- `GET /v1/service-accounts`
- `GET /v1/service-accounts/{id}`
- `POST /v1/service-accounts`
- `PATCH /v1/service-accounts/{id}`
- `DELETE /v1/service-accounts/{id}`
- `POST /v1/service-accounts/{id}/disable`
- `POST /v1/service-accounts/{id}/enable`
- `GET /v1/service-accounts/{service_account_id}/workload-identities`
- `GET /v1/service-accounts/{service_account_id}/workload-identities/{id}`
- `POST /v1/service-accounts/{service_account_id}/workload-identities`
- `DELETE /v1/service-accounts/{service_account_id}/workload-identities/{id}`

## sso-connections

Not built: nothing behind it does this yet.

- `GET /v1/sso-connections`
- `GET /v1/sso-connections/{id}`
- `POST /v1/sso-connections`
- `PATCH /v1/sso-connections/{id}`
- `DELETE /v1/sso-connections/{id}`
- `POST /v1/sso-connections/{id}/test`
- `POST /v1/sso-connections/{id}/sync`
- `PUT /v1/sso-connections/{id}/group-roles`
- `POST /v1/sso-connections/{id}/refresh-keys`
- `GET /v1/sso-connections/{id}/metadata`

## stream-rules

Not built: nothing behind it does this yet.

- `GET /v1/stream-rules`
- `GET /v1/stream-rules/{id}`
- `POST /v1/stream-rules`
- `DELETE /v1/stream-rules/{id}`

## subscription

Not built: nothing behind it does this yet.

- `GET /v1/subscription`
- `PATCH /v1/subscription`

## templates

Not built: nothing behind it does this yet.

- `GET /v1/templates`
- `GET /v1/templates/{id}`
- `POST /v1/templates`
- `PATCH /v1/templates/{id}`
- `DELETE /v1/templates/{id}`

## tenant

Not built: nothing behind it does this yet.

- `POST /v1/tenant/export`
- `PUT /v1/tenant/branding`

## threads

Not built: nothing behind it does this yet.

- `GET /v1/threads`
- `GET /v1/threads/{id}`
- `POST /v1/threads`
- `PATCH /v1/threads/{id}`
- `DELETE /v1/threads/{id}`
- `POST /v1/threads/{id}/publish`
- `POST /v1/threads/split`
- `GET /v1/threads/{thread_id}/items`
- `GET /v1/threads/{thread_id}/items/{id}`
- `POST /v1/threads/{thread_id}/items`
- `PATCH /v1/threads/{thread_id}/items/{id}`
- `DELETE /v1/threads/{thread_id}/items/{id}`
- `PUT /v1/threads/{thread_id}/items/order`

## tool-policies

Not built: nothing behind it does this yet.

- `GET /v1/tool-policies/{id}`

## trends

Not built: nothing behind it does this yet.

- `GET /v1/trends`
- `GET /v1/trends/{id}`

## usage

Not built: nothing behind it does this yet.

- `GET /v1/usage/counters`
- `GET /v1/usage/counters/{id}`
- `GET /v1/usage/events`
- `GET /v1/usage/events/{id}`

## webhooks

Not built: nothing behind it does this yet.

- `GET /v1/webhooks`
- `GET /v1/webhooks/{id}`
- `POST /v1/webhooks`
- `PATCH /v1/webhooks/{id}`
- `DELETE /v1/webhooks/{id}`
- `POST /v1/webhooks/{id}/test`
- `POST /v1/webhooks/{id}/rotate-secret`
- `POST /v1/webhooks/{id}/disable`
- `POST /v1/webhooks/{id}/enable`
- `GET /v1/webhooks/{endpoint_id}/deliveries`
- `GET /v1/webhooks/{endpoint_id}/deliveries/{id}`
- `POST /v1/webhooks/{endpoint_id}/deliveries/{id}/redeliver`

## workspaces

Not built: nothing behind it does this yet.

- `POST /v1/workspaces/{id}/clone`

## x

Not built: nothing behind it does this yet.

- `GET /v1/x/posts`
- `GET /v1/x/posts/{id}`
- `POST /v1/x/posts/{id}/like`
- `POST /v1/x/posts/{id}/unlike`
- `POST /v1/x/posts/{id}/repost`
- `POST /v1/x/posts/{id}/undo-repost`
- `POST /v1/x/posts/{id}/quote`
- `POST /v1/x/posts/{id}/reply`
- `GET /v1/x/posts/{id}/conversation`

## x-accounts

Not built: nothing behind it does this yet.

- `PATCH /v1/x-accounts/{id}`
- `GET /v1/x-accounts/{id}/capabilities`
- `PUT /v1/x-accounts/{id}/profile`
- `POST /v1/x-accounts/{id}/follow`
- `POST /v1/x-accounts/{id}/unfollow`
- `POST /v1/x-accounts/{id}/block`
- `POST /v1/x-accounts/{id}/unblock`
- `POST /v1/x-accounts/{id}/mute`
- `POST /v1/x-accounts/{id}/unmute`
- `POST /v1/x-accounts/{id}/pin`

## x-activity

Not built: nothing behind it does this yet.

- `GET /v1/x-activity`
- `GET /v1/x-activity/{id}`

## x-apps

Not built: nothing behind it does this yet.

- `POST /v1/x-apps`
- `PATCH /v1/x-apps/{id}`
- `DELETE /v1/x-apps/{id}`

## x-chat

Not built: nothing behind it does this yet.

- `GET /v1/x-chat/conversations`
- `GET /v1/x-chat/conversations/{id}`
- `GET /v1/x-chat/conversations/{conversation_id}/messages`
- `GET /v1/x-chat/conversations/{conversation_id}/messages/{id}`
- `POST /v1/x-chat/conversations/{conversation_id}/messages`

## x-communities

Not built: nothing behind it does this yet.

- `GET /v1/x-communities`
- `GET /v1/x-communities/{id}`
- `POST /v1/x-communities/{id}/post`

## x-compliance-jobs

Not built: nothing behind it does this yet.

- `GET /v1/x-compliance-jobs`
- `GET /v1/x-compliance-jobs/{id}`
- `POST /v1/x-compliance-jobs`

## x-lists

Not built: nothing behind it does this yet.

- `GET /v1/x-lists`
- `GET /v1/x-lists/{id}`
- `POST /v1/x-lists`
- `PATCH /v1/x-lists/{id}`
- `DELETE /v1/x-lists/{id}`

## x-media

Not built: nothing behind it does this yet.

- `GET /v1/x-media`
- `GET /v1/x-media/{id}`
- `POST /v1/x-media`
- `DELETE /v1/x-media/{id}`
- `PUT /v1/x-media/{id}/alt-text`
- `PUT /v1/x-media/{id}/captions`

## x-quota

Not built: nothing behind it does this yet.

- `GET /v1/x-quota/ledger`
- `GET /v1/x-quota/ledger/{id}`
- `GET /v1/x-quota/usage`
- `GET /v1/x-quota/usage/{id}`
- `GET /v1/x-quota/usage/summary`
- `GET /v1/x-quota/entries`
- `GET /v1/x-quota/entries/{id}`
- `GET /v1/x-quota/policies`
- `GET /v1/x-quota/policies/{id}`
- `GET /v1/x-quota/reads`
- `GET /v1/x-quota/reads/{id}`

## x-spaces

Not built: nothing behind it does this yet.

- `GET /v1/x-spaces`
- `GET /v1/x-spaces/{id}`

## x-webhooks

Not built: nothing behind it does this yet.

- `GET /v1/x-webhooks`
- `GET /v1/x-webhooks/{id}`
- `POST /v1/x-webhooks`
- `DELETE /v1/x-webhooks/{id}`
- `POST /v1/x-webhooks/{id}/validate`
