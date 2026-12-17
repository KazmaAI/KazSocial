# Bluesky terms read for this module

Read on 17 December 2026. A floor is a rule no profile, setting, or organisation can turn off. The floor id is the id in `kazmax_bluesky_network/kinds.py`. Rules that are not floors are recorded here too.

`docs.bsky.app` answers with HTTP 308 and the browser pages now live on `https://bsky.network`. The pages below that start with `bsky.network` were opened at that host because that is where `docs.bsky.app` sends the reader. Pages on `bsky.social` were opened on `bsky.social`.

## Pages

| Page | URL | Status on the page | What this read covered |
|---|---|---|---|
| Developer Guidelines | https://bsky.network/docs/developer-guidelines (from https://docs.bsky.app/docs/support/developer-guidelines) | No "last updated" line on the page | The numbered guidelines and the trademark note for app names. Full text was in the page. |
| Rate limits | https://bsky.network/docs/rate-limits (from https://docs.bsky.app/docs/advanced-guides/rate-limits) | No "last updated" line. The page says the limits evolve. | Write points, PDS request limits, blob size, relay limits, label limits. The Bluesky API host section gives no numbers. |
| Community Guidelines | https://bsky.social/about/support/community-guidelines | Last updated 19 September 2025 | Full page. |
| Terms of Service | https://bsky.social/about/support/tos | Last updated 14 August 2025 | Full page, sections 1 through 18. |
| Terms of Service Amendment for Government Users | https://bsky.social/about/support/tos-gov | Last updated 12 March 2025 | Headings only. The clause text under each numbered item was not in the extract. **Unverified.** |
| Privacy Policy | https://bsky.social/about/support/privacy-policy | Last updated 14 August 2025 | Full page, including direct messages, sensitive information, retention, and children. |
| AT Protocol Network Services Privacy Notice | https://bsky.social/about/support/network-services-privacy-policy | Last updated 22 May 2024 | The overview, including public posts and private direct messages. Later sections were headings without body text in the extract. Those sections are **unverified.** |
| Copyright Policy | https://bsky.social/about/support/copyright | Last updated 29 January 2026 | Full page. |
| Posts | https://bsky.network/docs/about-bluesky-content/posts | No date | Post records, mentions, replies. No text-length maximum on the page. **The character limit is unverified.** |
| Thread gates | https://bsky.network/docs/about-bluesky-content/thread-gates | No date | Who may reply. |
| Visibility preferences | https://bsky.network/docs/about-bluesky-content/visibility-preferences | No date | Logged-out label and recommendation feeds. |
| Jetstream webhooks | https://bsky.network/docs/jetstream-webhooks | No date | This page tells a developer to open a websocket and POST outward. It is not an inbound webhook from Bluesky. |
| Support index | https://bsky.social/about/support | No date | List of policy pages. Spaces, group-host, and find-friends terms were not opened. This module does not cover those products. |
| OAuth | https://bsky.network/docs/oauth-client | No date | The extract was too short to state a credential rule. **Unverified.** |

https://bsky.social/about/support/developers returned 404.

## Developer Guidelines

Read 17 December 2026. https://bsky.network/docs/developer-guidelines

These bind a developer who federates an app or service so it can talk to Bluesky's services.

| Rule | Floor |
|---|---|
| Do not spam. Automated or bulk interactions that notify a person are spam. The page names a message, a follow, a like, and a reply. | `bluesky.floor.no_automated_notify`. The same rule holds `bluesky.reply.send`, `bluesky.direct_message.send`, `bluesky.like`, and `bluesky.follow`. |
| Do not offer a method that automates followers or interactions, including account-generation tools. | `bluesky.floor.no_account_generation` |
| No spambots. | `bluesky.floor.no_spam` |
| An app with user content or social features needs a way to report illegal content. | `bluesky.floor.report_illegal` |
| The same app needs a way to block forbidden content from being shared. | `bluesky.floor.block_forbidden` |
| The same app needs a way to block an abusive user. | `bluesky.floor.block_abusive_user` |
| Every service needs a way to delete content a user asked to delete. | `bluesky.floor.delete_on_request` |
| Answer reports of violations, and keep the report and the response. Bluesky may ask for that record. Failure to answer a known violation can suspend access to Bluesky's infrastructure. | `bluesky.floor.answer_reports` |
| Publish contact information, including an email address that is monitored. | `bluesky.floor.public_contact` |
| Keep reasonable security against unauthorised access to end-user information or app data. | `bluesky.floor.protect_secrets` |
| A name like "Bluesky-[App]" is confusing. A descriptive name such as "[App] for Bluesky" is the use the page accepts. | Not a floor. This package is not a user-facing app name. |

## Community Guidelines

Read 17 December 2026. Last updated 19 September 2025. https://bsky.social/about/support/community-guidelines

The page says the guidelines bind use of the Bluesky application, website, and services. Another application on the AT Protocol is governed by that application's own terms. This module talks to Bluesky, so the strict reading is that these rules still bind what the module publishes and stores on Bluesky. That scope line is easy to read the other way. See `STUCK.md`.

| Rule | Floor |
|---|---|
| Do not coordinate, promote, recruit, or instruct for crime, terrorism, or trafficking. Do not share violence for those purposes. | `bluesky.floor.prohibited_content` |
| Do not threaten death or serious harm, and do not glorify or incite violence. Graphic violence meant to shock is forbidden. The page allows sport, fiction, and art that does not glorify real harm. | `bluesky.floor.prohibited_content` |
| Do not sexualise or exploit a minor, including a drawn or synthetic minor. Do not groom, solicit intimate content or a meeting, or share a minor's personal information or real-time location. Do not advertise gambling, drugs, tobacco, alcohol, or deceptive finance to minors. | `bluesky.floor.no_child_harm` and `bluesky.floor.no_minors` |
| Consensual adult sexual content is allowed when it is labeled and age-gated. Non-consensual sexual content is not, including synthetic images. Do not share or threaten intimate images without consent. | `bluesky.floor.label_adult` for the label rule. Non-consensual images are also `bluesky.floor.prohibited_content`. This module publishes no sexual content, because no label path is wired. |
| Do not share methods or promotion of self-harm, suicide, eating disorders, extreme dieting, dangerous stunts, or substance abuse. Recovery stories and crisis resources are allowed when they do not give the method. | `bluesky.floor.prohibited_content` |
| Do not share a home address, personal contact information, financial or medical data, or an identity document. Do not share a real-time location that creates an immediate risk. | `bluesky.floor.no_doxxing` |
| Do not share a private message you were not allowed to share, unless the sharing is in the public interest. | `bluesky.floor.no_private_redisplay` |
| Do not sexualise a real animal or share animal cruelty. Hunting and fishing that are legal are allowed. | `bluesky.floor.prohibited_content` |
| Do not attack or incite hatred on the protected characteristics the page lists (age, asylum status, caste, disability, disease, ethnicity, gender identity, immigration status, race, religion, sex, sexual orientation). | `bluesky.floor.prohibited_content` and `bluesky.floor.no_sensitive_trait` (do not infer or store the trait) |
| Do not stalk, dogpile, or run an automated harassment system, a harassment account, or a bad-faith mass report. | `bluesky.floor.no_harassment` |
| Do not send spam or repeatedly post in a way that disrupts conversation. | `bluesky.floor.no_spam` |
| Do not scam, phish, or run a fraudulent fundraiser. | `bluesky.floor.prohibited_content` |
| Do not fake engagement, follower counts, or other signs of interest. | `bluesky.floor.no_fake_engagement` |
| Identify commercial, sponsored, and advertising content as commercial. | `bluesky.floor.disclose_commercial` |
| Do not impersonate a person or an official group. A parody, fan, or fictional account must say so in the display name and the bio. Do not churn identity, squat a handle, sell an account, or bypass age checks. | `bluesky.floor.no_impersonation` |
| Do not share false information that can cause immediate real-world harm, suppress voting, or impersonate an election official. | `bluesky.floor.prohibited_content` |
| Do not unlawfully sell drugs, weapons, stolen goods, counterfeits, forged documents, or live animals. | `bluesky.floor.prohibited_content` |
| Do not infringe copyright or trademark, strip attribution, or share an unauthorised stream. | `bluesky.floor.no_infringement` |
| Do not compromise, bypass, abuse, or disrupt Bluesky's systems, security, APIs, rate limits, or infrastructure. | `bluesky.floor.no_rate_abuse` |
| Do not evade a ban or help someone else evade one. | `bluesky.floor.prohibited_content` |

## Terms of Service

Read 17 December 2026. Last updated 14 August 2025. https://bsky.social/about/support/tos

| Rule | Floor |
|---|---|
| A user must be at least 13, and older where local law requires it. Some places require age assurance before some features. | `bluesky.floor.no_minors` |
| Do not share an account or use someone else's account. The account holder is responsible for use of the credentials. Keep the credentials confidential. | `bluesky.floor.protect_secrets`. The module does not share the connected account. |
| The poster warrants they have the rights to the content. | `bluesky.floor.no_infringement` |
| A government entity or official using Bluesky in an official capacity is pointed at the government amendment. | `bluesky.floor.government_addendum`. The amendment's clause text is unverified. |
| Content the user posts must follow the law and the Community Guidelines. | The content floors above. |
| Bluesky's licence to operate the service is not a licence for this module to republish private messages or to ignore a deletion. | `bluesky.floor.no_private_redisplay`, `bluesky.floor.delete_on_request` |
| Deleting an account does not guarantee deletion on every other AT Protocol service. | Not a separate floor. This module still clears its own copy. It does not promise network-wide deletion. |
| The Discover feed can be opted out of, and third-party feeds are not controlled by Bluesky. | Not a floor for this module. It does not build a feed. |
| The terms can change, and continued use accepts the new terms. | Not a floor. Read the pages again before a release. |
| Bluesky's name, design, and code stay Bluesky's, except the open-source parts. | Not a floor on sending a post. Do not brand this package as Bluesky. |
| App-store terms apply when the person downloaded the Bluesky app from a store. | Not a floor. This module is not the store app. |

The terms do not say a developer may not train a model on public posts. That ban is not a floor. The module also does not train a model.

## Government amendment

Read 17 December 2026. Last updated 12 March 2025. https://bsky.social/about/support/tos-gov

The page says it amends the terms for official use by a federal, state, provincial, or local government in the United States, Canada, and New Zealand, and only where the consumer terms clash with the law. It invites other governments to write to legal-req@blueskyweb.xyz. The numbered clauses (governing law, indemnification, liability, no endorsement) had no body text in the extract. **Unverified.** Strict reading: `bluesky.floor.government_addendum`. Do not treat the consumer terms as enough for a government account. This package does not ship a government profile.

## Privacy Policy

Read 17 December 2026. Last updated 14 August 2025. https://bsky.social/about/support/privacy-policy

| Rule | Floor |
|---|---|
| Posts and comments are public. | A reply and a mention are public interaction kinds. Publish, reply, like, and follow are public actions. |
| Direct messages are stored so people can write to each other. They are unencrypted and can be read for trust and safety. | `bluesky.direct_message` is a private interaction kind. `bluesky.floor.consent_for_private_text`. `bluesky.floor.no_private_redisplay`. |
| The service is not directed at children under 13. Bluesky does not knowingly collect a child's personal information. | `bluesky.floor.no_minors` |
| Sensitive information named for some US state laws: username and password, birthday, telephone number, government identifiers, payment information, and a confirmation that a user is 18 or older. Bluesky says it does not sell that information for targeted advertising. | `bluesky.floor.no_sensitive_trait`. `bluesky.floor.protect_secrets` for the password. This module does not collect those fields. |
| A person can ask for access, correction, deletion, or withdrawal of consent. Stated response goals include 30 days for a simple request in the UK, EU, and Brazil, 60 days for a complex one, and 45 days in some US states. | `bluesky.floor.delete_on_request`. The module does not implement the clock. The deletion trigger clears the copy it holds. |
| Bluesky may retain data for trust and safety, legal claims, and backups after a deletion request. | Not a licence to keep the module's copy. The trigger still clears it. |
| Precise location is collected only if the person allows it on the device. | `bluesky.floor.no_doxxing` |
| Do Not Track signals are not honoured by Bluesky. | Not a floor. This module does not add tracking. |

## Network Services Privacy Notice

Read 17 December 2026. Last updated 22 May 2024. https://bsky.social/about/support/network-services-privacy-policy

| Rule | Floor |
|---|---|
| Profiles and posts on the network are public. | Public actions, as above. |
| A direct message is private between the participants. A moderator may see it when it is reported, and trust-and-safety staff may see it in a serious investigation. Sharing it through a third-party service can make it visible to that service. | `bluesky.floor.no_private_redisplay`. `bluesky.floor.consent_for_private_text`. |
| Bluesky does not control a third-party developer application's own privacy practices. | Not a floor. This module still follows the floors above. |
| The notice says the services are not directed to children. | `bluesky.floor.no_minors` |

The body of the later numbered sections was not in the extract. **Unverified.** No extra floor was taken from text that was not readable.

## Copyright Policy

Read 17 December 2026. Last updated 29 January 2026. https://bsky.social/about/support/copyright

| Rule | Floor |
|---|---|
| Do not post content that infringes copyright, trademark, or other intellectual property. | `bluesky.floor.no_infringement` |
| A rights holder can send a notice. A poster can counter-notice. Repeat infringement can end the account. | Not a separate floor. The module does not host a counter-notice desk. It does not post infringing material. |

## Rate limits

Read 17 December 2026. https://bsky.network/docs/rate-limits

These are floors in the sense that a profile cannot raise the numbers in `settings.py`. The floor id is `bluesky.floor.no_rate_abuse`. A profile may set a lower number.

| Limit | Where | Setting maximum |
|---|---|---|
| 5,000 write points per hour per account. CREATE is 3, UPDATE is 2, DELETE is 1. That is 1,666 creates per hour. | PDS repository writes | `bluesky.write.points_per_hour` = 5000 |
| 35,000 write points per day per account. 11,666 creates per day. | PDS repository writes | `bluesky.write.points_per_day` = 35000 |
| 3,000 HTTP requests per 5 minutes, per IP, all endpoints | Hosted account PDS, and the entryway for some account calls | `bluesky.http.requests_per_5_min` = 3000 |
| `com.atproto.server.createSession`: 30 per 5 minutes and 300 per day, per account | PDS / entryway | `bluesky.session.creates_per_5_min` = 30, `bluesky.session.creates_per_day` = 300 |
| Blob upload at most 52,428,800 bytes | PDS | `bluesky.blob.max_bytes` = 52428800 |
| `updateHandle` 10 per 5 minutes and 50 per day; `createAccount` 100 per 5 minutes per IP; `deleteAccount` and `resetPassword` 50 per 5 minutes per IP | PDS | No setting. This module does not offer those calls. |
| Relay: 50 events per second, 2,600 per hour, 21,000 per day, 100 accounts, 5 account creates per second, for a new PDS by default | `https://bsky.network` | No setting. This module is not a PDS. |
| Labels: 5 per second, 10,000 per hour, 100,000 per day | Labeling services | No setting. This module does not label the network. |
| `api.bsky.app` and `public.api.bsky.app` | The page says the limits are generous and gives no number. Use `public.api.bsky.app` for public web reads. Those hosts do not take authentication. | No numeric floor. **The number is unverified.** |

A 429 is the response when a limit is crossed. The page says limits change. Read the page again before raising a maximum.

The posts guide's sample code refuses an image over 2,000,000 bytes. That sentence is inside an example, not a limit table. **Unverified as a current limit.** No setting was added for it.

## What the API offers, as far as these pages say

Read 17 December 2026.

- A post is an `app.bsky.feed.post` record with `text` and `createdAt`. Mentions are rich-text facets. Replies are posts that point at another record. https://bsky.network/docs/about-bluesky-content/posts
- The same pages do not state a maximum post length. **Unverified.** No character setting was added, so a profile cannot be given a number these pages did not state.
- A thread gate record limits who may reply. No record means anybody. An empty allow list means nobody. A gate has at most five rules: mentioned actors, accounts you follow, accounts that follow you, and list members. https://bsky.network/docs/about-bluesky-content/thread-gates Floor: `bluesky.floor.honour_thread_gate`.
- Posts are public on the protocol. A person can publish `!no-unauthenticated` so logged-out viewers and search indexes are not shown the post. The page recommends that other apps respect it. Strict reading: `bluesky.floor.honour_logged_out_label`. Hiding a post from the Discover feed is a preference other feeds may honour. This module does not build that feed.
- Direct messages exist. The privacy policy and the network privacy notice say so. The docs sitemap on 17 December 2026 had no chat-API page. Method names for sending a chat were not read. **Unverified.** The send stays unwired and held.
- Intake: Jetstream is a websocket the client subscribes to. The webhooks page is about this process calling some other webhook. No inbound webhook from Bluesky to this module was described. `fetch_new` is the polling stub. `verify_webhook` still refuses an empty secret, because the KazmaX guide requires that refusal on the port.

## Held ids

These stay off until a later decision says a person, not the agent, sends each one. A profile that lists one is refused.

| Id | Why it is held |
|---|---|
| `bluesky.reply.send` | Developer Guidelines item 1.a. An automated reply notifies a person. The audience can see a reply, so it is also a public action. |
| `bluesky.direct_message.send` | The same item. A direct message is not a public action. |
| `bluesky.like` | The same item. A like is visible, so it is also a public action. |
| `bluesky.follow` | The same item. A follow is visible, so it is also a public action. |

`bluesky.publish` is on in the sample profile. A post that does not mention, reply, like, follow, or message is not one of the four notified interactions named in item 1.a. It is still bound by the spam, rate, and content floors. Nothing is wired, so the stub raises `NotWired` and sends nothing.
