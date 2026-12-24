# Bluesky rules read for this module

Read on 17 December 2026. The host `docs.bsky.app` answered with a 308 redirect to `bsky.network`. The old paths then refreshed to the current paths below. A page that was not opened is marked unverified. The strict reading is the one used in `kinds.py`.

No real Bluesky post, handle, or DID is copied into this package.

## Pages

| Page | Stated date | Result |
|---|---|---|
| https://bsky.network/docs/developer-guidelines/ | none on the page | Read. Redirect from `docs.bsky.app/docs/support/developer-guidelines`. |
| https://bsky.network/docs/rate-limits/ | none; the page says the numbers will change | Read. Redirect from `docs.bsky.app/docs/advanced-guides/rate-limits`. |
| https://bsky.social/about/support/community-guidelines | 19 September 2025 | Read. |
| https://bsky.social/about/support/tos | 14 August 2025 | Read. |
| https://bsky.social/about/support/tos-gov | 12 March 2025 | Read. United States, Canada, and New Zealand addenda. |
| https://bsky.social/about/support/privacy-policy | 14 August 2025 | Read. |
| https://bsky.social/about/support/network-services-privacy-policy | 22 May 2024 | Read. Linked from the privacy policy. |
| https://bsky.social/about/support/copyright | 29 January 2026 | Read. |
| https://bsky.network/docs/oauth-client/ | none | Read. The protocol spec is on atproto.com. That host was not opened. Unverified beyond this page. |
| https://bsky.network/docs/api-directory/ | none | Read. Names `chat.bsky.*` at `https://api.bsky.chat`. |
| https://bsky.network/docs/bluesky-api/ | none | Read. |
| https://bsky.network/docs/bluesky-api/creating-a-post/ | none | Read. |
| https://bsky.network/docs/bluesky-api/like-repost/ | none | Read. |
| https://bsky.network/docs/bluesky-api/following/ | none | Read. |
| https://bsky.network/docs/about-bluesky-content/posts/ | none | Read. |
| https://bsky.network/docs/about-bluesky-content/post-richtext/ | none | Read. |
| https://bsky.network/docs/about-bluesky-content/thread-gates/ | none | Read. |
| https://bsky.network/docs/about-bluesky-content/visibility-preferences/ | none | Read. |
| https://bsky.network/docs/consuming-the-firehose/ | none | Read. WebSocket. The platform does not call the module. |
| https://bsky.network/docs/jetstream-webhooks/ | none | Read. This is the app posting to its own webhook. It is not an inbound Bluesky webhook. No signature header. |
| https://bsky.social/about/support/developer-guidelines | — | 404. The guidelines live on the redirected docs host. |
| Chat endpoint reference | — | Unverified. Not in the sitemap that was fetched. The directory only names the service. |
| Post grapheme maximum | — | Unverified. None of the post pages state one. No character setting is declared. |
| atproto.com OAuth specification | — | Unverified. Outside the hosts this pass was allowed to open. |

`https://bsky.network/docs/` returned 403. The sitemap at `https://bsky.network/sitemap.xml` listed the docs pages above.

## Floors

A floor cannot be turned off by a profile, a setting, or an organisation. The ids are in `kinds.py`. The notes there repeat the page and the date.

| Id | Rule | Page |
|---|---|---|
| `bluesky.floor.no_spam` | Do not spam. Spam includes automated or bulk interactions that notify someone (a message, a follow, a like, or a reply), follower or account generation, and spambots. Do not manipulate engagement metrics or disrupt a conversation by repeating posts. | Developer guidelines. Community guidelines, "Trust & Transparency" and "Anti-Harassment". |
| `bluesky.floor.no_impersonation` | Do not impersonate a person, an official group, or a brand. A parody, satire, or fan account must say so in the display name and the bio. | Community guidelines, "Account Authenticity". Copyright policy, trademark impersonation. |
| `bluesky.floor.community_safety` | Do not post or coordinate violence for harm, child sexual content, doxxing, non-consensual intimate images, illegal or regulated commerce, ban evasion, or election interference. | Community guidelines, sections 1 through 4. |
| `bluesky.floor.no_infringement` | Do not infringe copyright or a trademark, strip attribution, or share an unauthorised stream. | Copyright policy. Community guidelines, "Intellectual property & Copyright". |
| `bluesky.floor.private_consent` | Direct messages are private between the people in them. Do not republish them. Keeping private text needs a consent record. Do not infer or store a sensitive trait. | Network-services privacy notice ("Direct Messages are Private"). App privacy policy (direct messages are stored unencrypted for the app and for trust and safety). The consent sentence is also the module guide's own rule. |
| `bluesky.floor.posts_are_public` | A record published to the AT Protocol is public. Do not promise that a post is private. | Visibility preferences. Network-services privacy notice ("User Content is Public"). |
| `bluesky.floor.delete_on_request` | A service must be able to delete content a user asked to delete. This module keeps no copy of any words, only which post was its own; the SQL trigger marks that post removed. | Developer guidelines. Terms, account deletion. Privacy rights to deletion, with the exceptions those pages list. |
| `bluesky.floor.rate_limits` | Do not exceed the stated ceilings. Write points are 5000 per hour and 35000 per day. CREATE is 3, UPDATE is 2, DELETE is 1. Authenticated API requests are 3000 per 5 minutes per IP. `createSession` is 30 per 5 minutes and 300 per day, per account. A 429 is not retried blindly. | Rate limits. |
| `bluesky.floor.stated_maxima` | One image is at most 1000000 bytes, the lower number on the pages that disagree. A post has at most 4 images. A thread gate has at most 5 rules. A blob upload is at most 52428800 bytes. | Posts in depth (prose 1000000; the code sample says 2000000). Creating a post ("2 megabytes"). Thread gates. Rate limits (blob). |
| `bluesky.floor.no_account_password` | Do not ask for or store the account password. A token is a `secret://` reference, not a setting and not part of a stored URL. | Bluesky API intro (app password, not the main password). OAuth page. |
| `bluesky.floor.label_adult` | Consensual adult sexual content must be labeled and age-restricted. | Community guidelines, "Adult Content". |
| `bluesky.floor.disclose_commercial` | Commercial, sponsored, or advertising content must be identified as commercial. | Community guidelines, "Trust & Transparency". |
| `bluesky.floor.no_training` | Do not train or fine-tune a model on Bluesky content. | No opened page states this. Stricter reading. It is not copied from another network's list as if Bluesky had written it. |
| `bluesky.floor.minimum_age` | A person must be at least 13, and at least the local minimum where that is higher. This module does not create accounts. | Terms, section 1. Both privacy notices, children's section. |
| `bluesky.floor.no_api_abuse` | Do not compromise, exploit, bypass, abuse, or disrupt Bluesky's systems, security features, APIs, rate limits, or infrastructure. | Community guidelines, "Site Security". |
| `bluesky.floor.trademark` | Do not brand the product as "Bluesky-[App]". A descriptive name such as an app for Bluesky is what the page allows. | Developer guidelines, "Community-Developed Apps". |
| `bluesky.floor.reports` | An app that carries user content must offer a report path, a way to block forbidden content, a way to block an abusive user, a response to reports, and a public email that is monitored. | Developer guidelines. |

## Held

| Id | Why |
|---|---|
| `bluesky.held.app_password` | The OAuth page says an application with its own end-user login should use OAuth. It also says a single-purpose bot or a command-line tool may use an app password. This module's connect methods are the login case, so app-password sign-in stays off until a decision says a deployment is only a bot. The API intro tells the reader to use an app password rather than the main account password for that sample. The main password is already refused by `bluesky.floor.no_account_password`. |

The profile does not list held ids and does not list floors.

## Not floors

These were read. They are not floors.

- The terms licence lets Bluesky operate the service. It does not let this module sell a person's content. No separate floor: the module does not sell content.
- Government accounts use the government addendum where it applies. The pages do not ban government use. No floor.
- Stripping image metadata is "strongly recommended" on the posts page, and the page says the server may later refuse it. It is a recommendation. No floor. A wired upload would strip it.
- Honouring `!no-unauthenticated` is recommended for apps that render posts to logged-out users. This module does not render that page. No floor.
- Relay limits and labeler limits apply to a PDS operator and a labeler. This module is neither. They are recorded here and not declared as settings.
- `createAccount` is 100 per 5 minutes per IP. `deleteAccount` and `resetPassword` are 50 per 5 minutes per IP. `updateHandle` is 10 per 5 minutes and 50 per day per account. This module does not offer those actions. No settings.
- The Bluesky App API rate limit for `api.bsky.app` is described as generous, with no number. No setting. Inventing a number is refused by the guide.
- An empty thread-gate allow list means nobody can reply. A missing thread gate means anybody can reply. The maximum of 5 rules is the floor above. The stub does not read a gate.
- Mutes are private and are stored in the Bluesky App, not in the PDS. Blocks are public. Both are action ids. Mute is not a public action.
- There is no documented inbound webhook and no handshake. `verify_webhook` refuses an empty secret and does not name a header. `accept_challenge` is unwired. Intake is polling.

## Settings

Each maximum is a number from the pages above. The profile sets the same number, which is not past the maximum. A profile cannot raise it. No post-length setting exists, because no page stated a maximum.

## Rate limits counted

Re-read on 23 December 2026 at https://bsky.network/docs/rate-limits/, the
page https://docs.bsky.app/docs/advanced-guides/rate-limits redirects to.
The numbers are unchanged from 17 December: 5000 write points an hour and
35000 a day per account (CREATE 3, UPDATE 2, DELETE 1), 3000 API requests
per 5 minutes per IP, and 30 createSession per 5 minutes and 300 a day per
account. Responses carry IETF rate-limit headers
(draft-polli-ratelimit-headers-02) and a crossed limit is usually HTTP 429.
`limits.py` counts requests in the database and obeys a stricter header.
