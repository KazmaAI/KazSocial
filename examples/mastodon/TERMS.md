# Mastodon rules read on 18 December 2026

The pages below were opened on 18 December 2026. Example payloads on those
pages contain real accounts and real posts. None of that text is copied
here or into the module. Names in the module are made up.

A floor is a rule no profile, setting, or organisation can turn off. A
rule the pages do not state is a floor only where this file says the
stricter reading was chosen. KazSocial's own guide also says not to infer or
store a sensitive trait, and not to keep private text after its expiry
without a consent record. Those are guide rules. They are not Mastodon
floors. This module does not write mention text into `mastodon_notes`.

## Pages

| Page | Last updated on the page | Read |
|---|---|---|
| https://docs.joinmastodon.org/api/oauth-scopes/ | 11 June 2026 | 18 December 2026 |
| https://docs.joinmastodon.org/api/rate-limits/ | 20 November 2022 | 18 December 2026 |
| https://docs.joinmastodon.org/methods/streaming/ | 1 May 2026 | 18 December 2026 |
| https://docs.joinmastodon.org/methods/statuses/ | not printed on the sections used | 18 December 2026 |
| https://docs.joinmastodon.org/entities/Status/ | 22 May 2026 | 18 December 2026 |
| https://docs.joinmastodon.org/methods/notifications/ | not printed on the sections used | 18 December 2026 |
| https://docs.joinmastodon.org/entities/Account/ | not printed on the sections used | 18 December 2026 |
| https://docs.joinmastodon.org/methods/accounts/ | not printed on the sections used | 18 December 2026 |
| https://docs.joinmastodon.org/methods/instance/ | not printed on the sections used | 18 December 2026 |
| https://docs.joinmastodon.org/entities/Instance/ | not printed on the sections used | 18 December 2026 |
| https://docs.joinmastodon.org/client/authorized/ | 21 November 2025 | 18 December 2026 |
| https://docs.joinmastodon.org/api/guidelines/ | 23 November 2025 | 18 December 2026 |
| https://docs.joinmastodon.org/methods/push/ | not printed on the sections used | 18 December 2026 |
| https://joinmastodon.org/covenant | no date on the page | 18 December 2026 |

https://docs.joinmastodon.org/api/ was requested and returned only the
title. It is unverified as a rules page. No separate developer agreement
or restricted-use policy was found from the pages above. Whether one
exists on another host is unverified. No rule from an unopened page is
treated as permission to do more.

## Rules

### OAuth scopes

The scopes page says access is limited by the scopes requested for the
token, and it recommends the most limited scopes. `read` is the default
when an application omits scopes, as of Mastodon 4.3, and that default may
change. Hierarchical scopes mean `read` includes `read:notifications` and
`read:statuses`, and `write` includes `write:statuses`.

This module's calls need `read:notifications` for the poll and
`write:statuses` for a reply. The connect methods are not wired. The
token is a vault reference, not a setting.

Not a floor by itself. The bot flag and the server-rules acknowledgement
are the floors that gate a send.

### Rate limits

https://docs.joinmastodon.org/api/rate-limits/ says the limits below are
hardcoded by default.

- Per account, and again per IP: 300 requests in 5 minutes, for every
  endpoint.
- `POST /api/v1/media`: 30 requests in 30 minutes.
- `DELETE /api/v1/statuses/:id` or `POST /api/v1/statuses/:id/unreblog`:
  30 requests in 30 minutes.
- `POST /api/v1/accounts`: 5 requests in 30 minutes, per IP.

The response headers are `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and
`X-RateLimit-Reset`. An endpoint can sit under more than one limit. The
headers describe the limit closest to being exceeded.

Floor: no. Setting: `mastodon.rate.max_per_5_min`, maximum 300. A profile
cannot raise it. A stored value above 300, below 1, or not a whole number
refuses the send. A missing value uses 300, which is the documented
default. The page says "by default", so a server may be stricter. This
module cannot read a server's live limit without calling that server.
Media and account-creation limits are not settings. Those calls are not
wired.

### Streaming, polling, and push

The streaming page documents a long-lived HTTP connection or a WebSocket.
The notification stream is `GET /api/v1/streaming/user/notification`, with
a user token and scopes `read:statuses` and `read:notifications`. Events
include `notification`. Public streams exist. This module does not open
one. Intake is `polling`.

Polling is `GET /api/v1/notifications` with `types[]=mention`, scope
`read:notifications`. The default page size is 40 and the maximum is 80
(notification limit note for 4.1.0). This module omits `limit` and uses
the server default. `min_id` is the cursor. No character maximum is taken
from that page size.

Web Push is `POST /api/v1/push/subscription` and the scope `push`. The
server then delivers to a subscription. That is the platform calling the
client. The delivery headers for the encrypted body were not copied off
the page in full, so they are unverified. This module does not subscribe.
`verify_webhook` does not invent a header name. An empty secret is
refused. `accept_challenge` stays unwired. There is no handshake on the
polling intake.

Not a floor. The choice of polling is recorded in `INTAKE`.

### Visibility

https://docs.joinmastodon.org/entities/Status/ defines four levels:

- `public`: visible to everyone, shown in public timelines.
- `unlisted`: visible to the public, not in public timelines.
- `private`: visible to followers and to mentioned users.
- `direct`: visible only to mentioned users.

The statuses method calls `direct` a private mention. A reply sets
`in_reply_to_id`. `visibility` on `POST /api/v1/statuses` is one of the
same four values. Quoting a `private` post restricts the quote. This
module does not quote.

Interaction kinds: `mastodon.mention` for `public` and `unlisted`,
`mastodon.followers_only` for `private`, `mastodon.direct` for `direct`.
The last two are private kinds. A reply uses the parent's visibility and
does not widen it. A `direct` parent is answered with `send_private`, not
with `reply`.

Not a separate floor. Widening is refused in the adapter.

### Posting

`POST /api/v1/statuses` needs a user token and `write:statuses`. `status`
is required unless `media_ids` is set. This module sends text and no
media. `Idempotency-Key` is an arbitrary client string. The page says keys
are stored for up to 1 hour so the same status is not created twice.
This module sends one new key per call and does not retry a timeout.
The same key on the simulator returns the first result and does not store
a second post.

`DELETE /api/v1/statuses/:id` deletes one of your own statuses. The method
stays unwired. The SQL trigger clears a stored copy when a deletion row
changes `kind` or `lifted_at`.

Not a floor. Duplicate suppression is the idempotency header, which the
adapter sends. An unknown outcome is not retried.

### Notifications

`mention` means someone mentioned you in their status. That is the poll
this module requests. Other types are ignored. IDs are opaque strings
(guidelines page). This module does not cast them to integers.

### Bot flag

`Account.bot` means the account may perform automated actions, may not be
monitored, or identifies as a robot, from `actor_type` `Application` or
`Service`. `PATCH /api/v1/accounts/update_credentials` takes `bot`, a
boolean, "whether the account has a bot flag."

The pages describe the flag. They do not say a client must set it.

Floor: `mastodon.floor.bot_flag`. Stricter reading. Allowed only when the
stored setting `mastodon.account.bot` is the text `true`. A missing read
is a refusal.

### Server rules and the covenant

`GET /api/v1/instance/rules` returns the rules of that server. The instance
entity also carries `rules`. The guidelines page says an application must
let the user log in to any Mastodon server. Each server sets its own rules.

https://joinmastodon.org/covenant is the commitment of servers that want to
be listed on joinmastodon.org: active moderation against racism, sexism,
homophobia and transphobia; daily backups; a second person with emergency
access; at least three months' notice before shutdown; presentable
metadata; server rules that are real rules, not only a free-text
description; a reachable contact. It also says not to block major email
providers and not to run in limited-federation mode if the server wants to
be promoted. Those bind the server's admins. They do not bind an API
client on their own. A bot on a listed server is still under that server's
rules.

Floor: `mastodon.floor.server_rules`. A send is allowed only when
`mastodon.server.rules_ack` is non-empty text the organisation stored
after reading that server's rules. The covenant itself is not a client
floor. This copy talks only to `127.0.0.1`, because the task forbids a
real server. That does not meet the guideline that an app must reach any
server. It is a limit of this copy, not a claim that Mastodon requires
loopback.

### Character length

`configuration.statuses.max_characters` is an integer per server. The
example on the instance page shows 500. The attribute text does not say
that 500 is every server's maximum. `characters_reserved_per_url` in the
same example is 23, and the guidelines page says URLs in text always count
as 23 characters.

No character setting is declared. 500 is not used as a maximum. 23 is not
used as a status-length setting.

### Engaged first, and mentions in the text

The pages do not say to reply only after the other account writes, and
they do not say to avoid `@` in a reply. A mention in the status text is
how Mastodon addresses an account. `in_reply_to_id` is what makes a status
a reply.

Floor: `mastodon.floor.engaged_first`. Stricter reading, and the module's
scope is mentions, replies, and private mentions from people who engaged
first. `reply` and `send_private` are allowed only when the proposal names
the mention. `publish` is refused by this floor and is held.

Floor: `mastodon.floor.no_uninvited_mention`. Stricter reading. Text that
contains `@` or the full-width `@` is refused, so a status does not name
another account. The reply is tied with `in_reply_to_id` instead.

### Sign-in

The authorized-client page states the authorization-code parameters.
`GET /oauth/authorize` takes `client_id`, `scope`, `redirect_uri`, and
`response_type=code`. `POST /oauth/token` takes `grant_type=authorization_code`,
`client_id`, `client_secret`, `redirect_uri`, and `code`. The code is
single use. The page says to treat the code and the access token as
passwords, and to encrypt the token at rest. A password is not a setting.
`start_connect` and `finish_connect` stay unwired. The page does state the
parameters. See STUCK.md.

### What is not a floor

- The covenant's duties for listed servers.
- The recommendation to request narrow scopes.
- Idempotency, which the adapter does and `check` cannot see.
- Edits, polls, quotes, and deletes. The network has them
  (`capabilities` says so for edits, polls, quotes, and deletes). The
  methods are not wired. Delete stays `NotWired`. There is no edit method
  on `NetworkPort`.
- Favourites and boosts. The API has them. This module does not declare
  them.
- Training on platform content. No page opened here states that rule.
  This module has no training path.
- One reply per interaction. No page opened here states that rule. It is
  not copied from another network. The idempotency key stops a duplicate
  submit of the same post. It does not stop a second, different reply.
