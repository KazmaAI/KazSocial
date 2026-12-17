# Slack rules read for this module

Read on 2026-12-17. A floor is a rule no profile, setting, or organisation can
turn off. This module is a staff channel. The developer guide, section 5,
says a staff channel declares no floors of its own, so none of these rules
is a `FLOORS` id. The rules still bind the module. Where a page only
recommends, the stricter reading is marked.

A page that was not opened is unverified. The strict reading is recorded
with it.

## Pages opened

| Page | What it says about its date | Read |
|---|---|---|
| [API Terms of Service](https://slack.com/terms-of-service/api) | Effective 10 October 2025 | 2026-12-17 |
| [Slack App Developer Policy](https://docs.slack.dev/developer-policy) | Effective 10 December 2024. `https://api.slack.com/developer-policy` redirects here | 2026-12-17 |
| [Marketplace submission guidelines](https://docs.slack.dev/slack-marketplace/slack-marketplace-app-guidelines-and-requirements) | No effective date on the page | 2026-12-17 |
| [Verifying requests from Slack](https://docs.slack.dev/authentication/verifying-requests-from-slack) | No effective date on the page | 2026-12-17 |
| [Rate limits](https://docs.slack.dev/apis/web-api/rate-limits) | No effective date on the page | 2026-12-17 |
| [chat.postMessage](https://docs.slack.dev/reference/methods/chat.postMessage) | No effective date on the page | 2026-12-17 |
| [Using HTTP Request URLs](https://docs.slack.dev/apis/events-api/using-http-request-urls) | No effective date on the page | 2026-12-17 |
| [Slack platform usage guidelines](https://slack.com/intl/en-gb/help/articles/15011454176915-Slack-platform-usage-guidelines) | No date on the page | 2026-12-17 |

## Pages named, not opened (unverified)

The opened pages link to these. They were not read. The strict reading is
used until they are opened.

- Marketplace Agreement
- Security Review
- Brand Guidelines
- Privacy Policy
- Acceptable Use Policy
- Partner Terms
- Customer Terms of Service
- The page that compares HTTP request URLs with Socket Mode
- Block Kit button-element limits
- The May 2025 API Terms changelog as its own page. The non-Marketplace
  limit for `conversations.history` and `conversations.replies` is taken
  from the rate-limits page, which was opened.

Strict reading of the unread pages: do not commercially distribute this
module, do not use Slack brand marks, do not treat an unread page as
permission, and do not open a websocket intake.

## Floors

These cannot be turned off. The code that would call Slack is not wired.
A pure function answers only where the guide allows a function to answer.
`verify_webhook` returns false for an empty signing secret or a blank
signature or timestamp. Any other request raises `NotWired`.

| Rule | Page | Floor |
|---|---|---|
| Verify each Events API, shortcut, slash-command, and interactive request with the app signing secret. An empty or blank secret is refused. | Verifying requests, read 2026-12-17. Marketplace guidelines, "Authenticating requests" | Yes |
| The signature header is `X-Slack-Signature`. The timestamp header is `X-Slack-Request-Timestamp`. Header names are case-insensitive. A missing header is not an empty secret. A blank header value is refused. | Verifying requests, read 2026-12-17 | Yes. It is part of the verification floor |
| Use the signing secret, not the deprecated verification token, for real events. | Verifying requests. Events request URLs, "URL verification handshake" | Yes |
| Reject a timestamp more than five minutes from local time. The page shows this inside the example recipe. The stricter reading makes the five minutes a floor. | Verifying requests, step 2, read 2026-12-17 | Yes. Stricter reading. The pure function `timestamp_within_window` answers. The port method does not return a pass |
| Compare signatures with a constant-time compare. The page calls this a best practice. The stricter reading makes it a floor. | Verifying requests, step 5, read 2026-12-17 | Yes. Stricter reading. Not executed, because the port method never accepts a request |
| The signing secret and tokens stay in the vault as `secret://` references. They are not settings, logs, URLs, or repository text. | Developer guide. Marketplace guidelines, "OAuth and tokens". Developer policy, "Use of Data" | Yes |
| Do not use Slack data to train an LLM. | Developer policy, "Use of Data". API Terms, "Data Usage by Third Parties". Marketplace guidelines, unsuitable apps and "AI components" | Yes |
| Do not collect, store, or use Data without consent. Do not keep a copy in order to profile a person. Do not use Data for surveillance. Do not ask for a password or a full payment number. | Developer policy, "Use of Data" | Yes |
| Do not use one organisation's API Data to benefit another organisation. | API Terms, "Data Usage by Third Parties" | Yes. Row security on `tenant_id` is the boundary this module can enforce |
| Delete Data within 14 business days of uninstall or of discontinuing the app. | Developer policy, "Use of Data" | Yes. Unwired. No deletion job is invented |
| Tell affected users and Slack immediately after a breach. | Developer policy, "Data breach" | Yes. It is an organisation duty. There is no switch for it |
| Do not call an unpublished API, and do not rely on undocumented behaviour. | Developer policy, "Security". API Terms, "Modifications to our APIs" | Yes |
| TLS 1.2 or newer on Slack endpoints. The Web API is HTTPS. | Marketplace guidelines, "TLS". API Terms are silent on the version; the marketplace page states 1.2 | Yes. Outbound calls go through `HttpClientPort` only |
| Do not exceed a stated rate, and do not invent a ceiling Slack did not publish. One `chat.postMessage` per second per channel is the general allowance. Bursts and the workspace ceiling ("several hundred" per minute) have no exact number, so a second post in the same second is refused. On HTTP 429, wait for `Retry-After`. Do not retry a write whose outcome is unknown. | Rate limits, read 2026-12-17. `chat.postMessage`, "Rate limiting", read 2026-12-17. Developer guide on unknown outcomes | Yes. `another_post_allowed` answers. No rate setting is declared, because the unpublished burst is not a number |
| Limit `text` to 4000 characters. The page says "for best results", and it truncates past 40000. The stricter reading uses 4000 as the maximum a profile cannot raise. | `chat.postMessage`, "Truncating content", read 2026-12-17 | Yes. Stricter reading. Setting `slack.message.max_chars` |
| Do not post as another person unless that person acted and the extra scope was granted. This module does not request that scope. | `chat.postMessage`, "Sending messages as other entities". Marketplace guidelines, "Notifications" | Yes |
| Request only the scopes a wired call needs. Nothing is wired, so no scope is requested. History, search, admin, and identity scopes are not used. | Developer policy, "Use of Data". Marketplace guidelines, "Scope & Data access" and unsuitable apps | Yes |
| Do not export or back up Slack messages, and do not call the Discovery API, the Data Access API, or the Real-Time Search API. | API Terms, "API-Specific Terms" and "Data Usage by Third Parties". Marketplace unsuitable apps. Platform usage guidelines | Yes |
| Do not undermine Slack access controls. Do not show a private channel's content to someone who cannot see it in Slack. | API Terms, "API Access" (E-style access-control clause). Marketplace guidelines, "The privacy model" | Yes |
| Do not impersonate a person, spam, harass, or send a notification the person would not expect. | Developer policy, "Law and Safety". Marketplace guidelines, "Notifications" | Yes |
| An approval card is bound to the draft version shown. A different version is refused. The governor owns the decision row. This module does not tally it. | Marketplace guidelines, "AI components": do not let AI make a consequential decision without human review. The stricter reading treats publishing a draft as consequential. The developer guide, section 5, requires the card and forbids the adapter from tallying | Yes. `version_shown` answers. It is not a `FLOORS` id, because section 5 says a staff channel has no floors of its own |
| Echo the `url_verification` challenge with HTTP 200. For later events, use the signing secret, not the `token` field. | Events request URLs, "Respond to the challenge", read 2026-12-17 | Yes. `handshake` stays `NotWired`, because the guide says a platform method raises `NotWired` and only `floors`, `check`, and `capabilities` may return. A channel has none of those |
| OAuth `state` is required when a connect flow is wired, to prevent forgery. | Marketplace guidelines, "OAuth and tokens" | Yes. `connect` is `NotWired`, so no OAuth request is built |
| Do not create accounts in bulk, mine cryptocurrency, run load tests, or penetration-test Slack without written consent. | Platform usage guidelines, read 2026-12-17 | Yes. This module has no such path |
| Commercial distribution needs the Marketplace or a separate Slack or Salesforce agreement. An app built only for one organisation is outside that sentence. | API Terms, "Commercial Distribution", read 2026-12-17 | Yes for distribution. This package is a staff channel for the organisation that installs it. It is not submitted to the Marketplace |
| Applications on Slack's platform are limited to ECCN EAR99 or 5D992. | Developer policy, "Export Controls" | Yes for distribution. This module does not classify itself. Unverified beyond that sentence |
| Children under 16 may not use the application. | Developer policy, "Law and Safety" | Yes. A staff channel is for staff. There is no child account path |
| Do not use Data to contact a person outside Slack without a separate permission. Do not put ads in the app. Do not sell or share Data. | Developer policy, "Use of Data" and "Business" | Yes |

## Not floors

| Rule | Why it is not a floor |
|---|---|
| Mutual TLS, as an alternative to the signing secret | The verification page offers it. This module uses the signing secret. Mutual TLS is not required |
| Socket Mode | The events page links a comparison that was not opened. Unverified. The strict reading keeps HTTP request URLs and does not open a stream |
| Web API tier numbers written as "1+", "20+", "50+", "100+" | These are minimum allowances plus an unpublished burst. Declaring one of them as a maximum would invent a number. No setting is declared |
| Non-Marketplace `conversations.history` and `conversations.replies` at Tier 1, at most 15 objects | The rate-limits page states this. This module does not call those methods. No setting is declared |
| Events API cap of 30,000 deliveries per workspace per app per 60 minutes | Slack's delivery cap, not a number a profile sets. No setting is declared |
| Incoming webhooks at one per second | This module does not register an incoming webhook. Posting, once wired, is `chat.postMessage` |
| `markdown_text` limited to 12,000 characters | A different field. The stricter `text` figure of 4000 is the one declared |
| RTM 16 kilobyte disconnect and the legacy RTM API | The rate-limits page marks RTM as legacy. This module does not use it |
| Marketplace listing length, icon size, support response in two business days, and install-count minimums | They bind a Marketplace submission. This module is not submitted. Unverified where they live only in an unread agreement |
| The starter's link-code maximum of 30 minutes | Slack does not state it. It stays because the channel starter declares it. It is a module bound, not a Slack floor. A profile may set fewer and cannot set more |
| The ten-second HTTP timeout in the starter | Slack does not state it. The starter's call keeps it |

## What the stub refuses today

- An empty or blank signing secret.
- A blank `X-Slack-Signature` or a blank `X-Slack-Request-Timestamp`.
- A missing signature or timestamp: `NotWired`, which is not treated as an empty secret.
- A message or a card whose text is longer than 4000 characters. Nothing is handed to `HttpClientPort`.
- A card with no draft id or no version. Nothing is handed to `HttpClientPort`.
- A URL or a body that contains `secret://`.
- A second redeem of a one-time code, and a second issue while that code is outstanding.
- A decision version that is not the version on the card. No approval row is written.

A request that carries a non-blank secret and non-blank Slack headers is not
accepted. The method raises `NotWired`. No call is made to `slack.com` or
`api.slack.com`.
