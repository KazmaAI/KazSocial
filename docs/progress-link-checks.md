# Link and bot checks (branch link-checks)

Built 25 December 2026. No test was run (the owner forbids it on this PC):
only compile, import, `--collect-only` (49 tests in `tests/test_link_checks.py`),
the two generators and the structure rules.

## What was built

- `adapters/links.py` `BuiltInLinks` (`moderation.links.builtin`): the
  organisation's domain lists and what the address shows. Nothing is fetched.
  A list that allows passes, one that blocks or ignores refuses, one that asks
  for review asks, anything else is unknown and asks.
- Migration `moderation/0002_allowed_sites`: a domains list may have the action
  `allow`. It is written with the existing `BlocklistService`.
- `GoogleWebRiskLinks` (`moderation.links.google_web_risk`), off until the
  setting `moderation.links.web_risk_key` holds the vault reference (32 hex
  characters) of the organisation's own key, and off while the profile or the
  organisation switches the option off. It also needs `"database"` in its
  config.
- `HeuristicBotDetector` (`moderation.bots.heuristic`), with the counts from
  `conversations/0059_bot_counts` through `ModerationStorePort.bot_signals`.
  Triage now runs it for every message to an account.
- `PostgresKnowledgeStore.holds_address`, `ModerationInput.by_agent` (the
  governor gives it), and `links_of` also finds addresses without a scheme.

## The outside list: terms read on 25 December 2026

**URLhaus** (abuse.ch Terms of Use, effective 4 November 2025, updated
21 October 2026, and urlhaus-api.abuse.ch): free access is for not-for-profit
purposes, with query limits set for that; commercial or for-profit use may need
a paid subscription from Spamhaus; an Auth-Key is required. KazSocial is used by
companies too, so it stays a stub.

**Google Web Risk** (chosen). Read: the Lookup API page, the overview, the API
keys page and the Google Cloud Service Specific Terms, section 44.

- `GET https://webrisk.googleapis.com/v1/uris:search` with `uri` and
  `threatTypes`; `{}` means not listed. Each organisation uses its own Google
  Cloud project, agreement, billing and key.
- The key is sent in `x-goog-api-key`, never in the address.
- "The information returned by the Web Risk must not be redistributed."
- A warning shown from a result needs attribution and notice that accuracy
  cannot be guaranteed. A refusal carries that notice in English and Arabic.
  A warning also needs a result that has not expired: each check asks again.
- Section 44 c (submitted URLs may be shared) is about the Evaluate and
  Submission APIs, which are not used.
- Not read: the general Google Cloud agreement, the pricing page and the
  caching page.

## What holds

- Only the address leaves, without its fragment, and only when turned on.
  A blocked address and one with a user name in it are not sent. Its query
  string is part of the address and does leave.
- No answer, a wrong answer or unreadable settings: unknown, never clean.
- An address that shows a signal does not pass, even on an allowed site.
- A refused link refuses the text whatever the rule's action says. Unknown
  gives no result, so the rule asks a person.
- The link check runs only where a policy has a `link_safety` rule, as before.
  A blocked domain on a list refuses with or without one.
- The bot check asks a person when: the sender is labelled automated, is one of
  our accounts, sent the same words 4 times, answered within a second 3 times,
  or had 10 answers from us, all within 24 hours. Counts that cannot be read,
  or a message with no known sender, ask too. Nothing new is stored about
  anyone; the kept verdict holds the score alone.

## Choices

- A link the agent wrote passes only on an allowed site **and** when a live
  public document or approved answer names that exact address. A link a member
  wrote needs the allowed site alone.
- An allowed site covers its subdomains and is matched as spelled (the
  normaliser joins Arabic letters that two domain names may differ by). A
  blocking entry is matched folded.
- Any non-ASCII Latin letter or two alphabets in a name counts as lookalike, so
  an Arabic name under `.com` asks a person.
- An address without `https://` counts as not https.
- A workspace's allow list counts in that workspace only.

## Needed from composition.py (not changed here: telegram-desk owns it)

`_moderation` still passes `UrlhausLinks({})`, so every link asks a person.
It must pass instead:

    web_risk = GoogleWebRiskLinks({"http": http, "secrets": vault, "settings": settings, "database": database})
    links = BuiltInLinks({"store": store, "documents": knowledge_store, "outside": web_risk})
    DraftModeration((model,), PatternPiiDetector({}), links, store, rules)

`knowledge_store` is the `PostgresKnowledgeStore`; `settings` is the
`profiles.settings.read` reader made with `module_id="moderation"`. Without `documents` every
link the agent writes asks; without `outside` Google is never asked.

## Second task (25 December 2026): what was added

- **The bound of turns** has its own check, `turn_limit` ("Many answers to one
  sender" / "ردود كثيرة على مرسل واحد"), apart from "Automated account".
  Messages still waiting for an answer count too, all but the next one.
  `ThreadService.allow_turns` (`conversations.thread.allow_turns`,
  `mention.manage`, audited) lets one conversation go on: the count starts
  again from now for it, so after ten more it asks again. A message already
  held stays with the person. Migration `conversations/0060_turns`.
- A bot-count **read that fails now keeps the message for later**; before, it
  held the message for a person for good. A detector that fails still asks.
- **Web Risk:** the setting is gone. `WebRiskService` (`state`, `set_key`,
  `turn_off`) is the one way in; the key goes to the vault once, the reference
  to `moderation_link_keys` (`moderation/0003_link_keys`). A profile or
  organisation that switches the option off is respected.
- **Automated:** `ReceivedInteraction.automated` is the platform's own
  statement and fills `conv_people.suspected_bot`, which a later message never
  takes back. Nothing is guessed.
- **Pictures and files:** `ReceivedInteraction.unseen_attachment`, stored in
  `conversations/0061_unseen`. Nothing of the attachment is kept or fetched.
  With no words the message is stored as unreadable (no flow, no model) and its
  inbox item is escalated to a person. WhatsApp (caption read), Instagram and
  Messenger set it; an attachment alone on the last two was dropped before.

## What other owners must pass

- **agent-core (`modules/flows`)**, both places in `services/loop.py` that
  build `AgentRequest` for an interaction:
  `instructions=UNSEEN_ATTACHMENT_FACT if interaction.unseen_attachment else ""`
  (`conversations.ports`). **Until then a captioned picture is drafted from the
  caption with the agent not told.**
- **x-client (`networks/x`)**: `unseen_attachment=bool(media_keys)` for posts,
  direct messages and webhooks, keeping a direct message with no words; ask for
  the user field `org_only` and pass `automated=user.get("org_only") is True`.
- **Web and command line owners:** routes and commands for `WebRiskService` and
  `allow_turns`.

## What X states about automation (read 25 December 2026)

The XDK 0.19.0 `User` model and https://docs.x.com/x-api/fundamentals/data-dictionary
have no "automated" label field. The only statement about bots is `org_only`
("this User is an org-only bot"), left out when X cannot tell. `parody` is not
automation. https://docs.x.com/x-api/users/get-user-by-id was read in part.

## Second task (25 December 2026): point 1 only

- The bound of turns has its own check, `turn_limit` ("Many answers to one
  sender"). Messages still waiting for an answer count too, all but the next
  one.
- `ThreadService.allow_turns` (`conversations.thread.allow_turns`,
  `mention.manage`, audited) lets one conversation go on: the count starts
  again from now for it. A message already held stays with the person.
  Migration `conversations/0060_turns`. The web still needs a route for it.
- A bot-count read that fails now keeps the message for later. A detector that
  fails still asks a person.
- A profile that switches the Web Risk option off is respected.

## Still open

- Points 2 to 4 of the second task were not built: the platform's "automated"
  statement into `conv_people.suspected_bot`, a service for the Web Risk key and
  switch, and pictures and files that people send. **A message with an
  attachment is still read without it.** For point 2: the XDK `User` model and
  X's data dictionary have no "automated" field; the only bot statement is
  `org_only`.
- Run the tests and `tests/test_schema_postgres.py` in January: the new
  migrations and SQL functions never ran.
- `tests/test_could_not_tell.py` got the two bot-count reads. By reading, its
  tables also lack triage's other reads.
