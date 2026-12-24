# Discord's rules, as read on 19 December 2026

Every rule below names the page it came from. A page that could not be read
is marked **unverified**, and the strict reading is the one recorded.

A **floor** is a rule no profile, setting or organisation can turn off. The
developer guide (section 5) says a staff channel declares no floors of its
own and no `FLOORS` tuple, so this file records the floors and the module's
design keeps them; they are not network floor ids.

## Pages read

| Page | URL | State on the page |
|---|---|---|
| Developer Terms of Service | https://discord.com/developers/docs/policies-and-agreements/developer-terms-of-service (served from support-dev.discord.com/hc/en-us/articles/8562894815383) | Effective 8 July 2024, last updated 6 June 2024 |
| Developer Policy | https://support-dev.discord.com/hc/en-us/articles/8563934450327-Discord-Developer-Policy | Effective 8 July 2024, last updated 6 June 2024 |
| Interactions Overview | https://discord.com/developers/docs/interactions/overview | Current documentation |
| Receiving and Responding to Interactions | https://discord.com/developers/docs/interactions/receiving-and-responding | Current documentation |
| Components Overview | https://discord.com/developers/docs/components/overview | Current documentation |
| Component Reference | https://discord.com/developers/docs/components/reference | Current documentation |
| Message Resource | https://discord.com/developers/docs/resources/message | Current documentation |
| Rate Limits | https://discord.com/developers/docs/topics/rate-limits | Current documentation |

Not read: Discord's Terms of Service, the Community Guidelines, the
Monetization Terms and the Privacy Policy. The Developer Terms incorporate
them by reference. Anything they add beyond the pages above is unverified
here, and this module takes the strict reading: it stores as little as it
can, and nothing it stores leaves the organisation.

## Rules and floors

| Rule | Page | Floor? | What it means for this module |
|---|---|---|---|
| Use API Data only for the stated functionality of the app. | Developer Policy 15 | **Floor** | Staff links and approval cards are the only rows the module keeps; there is no analytics table. |
| Do not use API Data to profile users, their identities or their relationships, to discriminate, or for eligibility decisions. | Developer Policy 16 | **Floor** | The module stores a Discord user id and a staff member reference for linking. It stores no traits, no history and no inference. |
| Do not disclose API Data to data brokers, ad networks or monetization services. Do not sell or commercialize API Data. | Developer Policy 17, 18 | **Floor** | Nothing leaves the tenant's database except a card sent back to the same Discord workspace. |
| Do not re-identify, de-anonymize or reverse API Data. | Developer Policy 19 | **Floor** | The module never combines Discord data with another source. |
| Do not mine or scrape Discord content. | Developer Policy 20 | **Floor** | Intake is an interaction webhook only; the module reads no message history. |
| Do not train machine-learning or AI models on message content unless Discord gives express permission. | Developer Policy 21 | **Floor** | The module stores no training copy. A card's text lives in the message Discord holds and in the draft the governor already owns. |
| Do not modify an account or start processes for a user or server without explicit permission, clearly described. | Developer Policy 1, 2 | **Floor** | Linking needs a one-time code the member redeems themselves; the module never joins a workspace on its own. |
| Respect opt-out, block and removal; do not bypass privacy, safety or security features. | Developer Policy 3 | **Floor** | A member who removes the app or blocks it is not linked again automatically. |
| Do not request or collect passwords, access tokens or other credentials. | Developer Policy 4; Developer Terms 2(d) | **Floor** | The one-time code is not a Discord credential, and the module never asks for a password or token. |
| Do not contact users without explicit permission, and do not target them with ads or marketing. | Developer Policy 5, 6, 7 | **Floor** | Cards go only to staff chats the organisation configured; nothing is a promotion and nothing is sent outside Discord. |
| Keep developer credentials confidential, encrypted when stored where third parties can reach them, and out of open-source projects. | Developer Terms 2(d) | **Floor** | The signing public key and any bot token are vault references, never settings or repository files. |
| Promptly update and delete API Data on request, when no longer needed, when the app stops, or when access ends. | Developer Terms 5(b) | **Floor** | The tables are tenant-scoped with row security; a link or card can be deleted per row. |
| Use reasonable efforts to protect API Data, including encryption at rest and administrative, physical and technical safeguards. | Developer Terms 5(c) | **Floor** | Secrets stay in the vault; the database is the organisation's and row security is enabled and forced. |
| Provide a privacy policy that says what is collected, how it is used and how to delete it. | Developer Terms 5(a) | **Floor** | This module ships no privacy page of its own. The organisation's policy must cover the two rows it stores. Recorded as a gap in STUCK.md. |
| Do not exceed Discord's rate limits or attempt to circumvent them. | Developer Terms 2(b); Rate Limits | **Floor** | The adapter makes one outbound request per action and reads the rate-limit headers of the response. It never retries on 429 by itself. |
| Do not hard-code rate limits; read the response headers. | Rate Limits | Not a floor (operational) | The module declares no numeric rate setting, because Discord states no fixed per-route number. It reads `X-RateLimit-*`. |
| All bots can make up to 50 requests per second; interaction endpoints are not bound to the bot global limit. | Rate Limits | Not a floor (operational) | Recorded, not turned into a setting: a per-route limit is not a fixed number. |
| Validate `X-Signature-Ed25519` and `X-Signature-Timestamp` on every interaction request, and answer 401 when the signature fails. | Interactions Overview; Receiving and Responding | **Floor** | `verify_webhook` refuses an empty secret, a missing header, bad hex, a bad signature and a body that is not text. |
| Acknowledge a PING with a PONG (`type: 1`). | Interactions Overview | Not a floor (protocol) | `handshake` answers `None`; a PING is a POST interaction, and `parse_webhook` reads it as nothing to act on. |
| Respond to an interaction within 3 seconds; tokens last 15 minutes. | Receiving and Responding | Not a floor (protocol) | The adapter acknowledges through `acknowledge`; the timing is the runtime's. |
| Interaction responses use the callback endpoint, or the original response can be edited. | Receiving and Responding | Not a floor (protocol) | `acknowledge` posts to the callback endpoint; a card is posted to the member's direct message. The simulator models both. |
| Component `custom_id` is 1-100 characters and unique per message; button label is at most 80 characters. | Component Reference | Not a floor (technical limit) | `settings.py` declares the custom id maximum of 100; the card builder keeps ids under it. |
| A message's content is at most 2000 characters. | Message Resource | Not a floor (technical limit) | `settings.py` declares the maximum 2000; the adapter refuses a longer card. |
| Components need `IS_COMPONENTS_V2` for the new layout; legacy components still work. | Components Overview | Not a floor (technical choice) | The card uses an action row of buttons, which is legacy-compatible. |

## What the module chose when a page was silent

- Discord states no signature timestamp tolerance. The module verifies the
  signature over the timestamp exactly as Discord sends it and invents no
  freshness window. Recorded in STUCK.md.
- Discord states no per-route rate number. The module declares no rate
  setting and does not retry.
- Discord's terms ask for a privacy policy; the module ships none, because
  the guide gives a module no place for one. Recorded in STUCK.md.
