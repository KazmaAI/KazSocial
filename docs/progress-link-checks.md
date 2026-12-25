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
  organisation gives its own key through `WebRiskService`.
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

## Second task (25 December 2026): what was added

- The bound of turns has its own check, `turn_limit` ("Many answers to one
  sender"). Messages still waiting for an answer count too, all but the next
  one.
- `ThreadService.allow_turns` (`conversations.thread.allow_turns`,
  `mention.manage`, audited) lets one conversation go on: the count starts
  again from now for it. A message already held stays with the person.
  Migration `conversations/0062_turns`. The
  conversation page has its button (`POST /v1/dm-conversations/{id}/go-on`).
- A bot-count read that fails now keeps the message for later. A detector that
  fails still asks a person.
- A profile that switches the Web Risk option off is respected.

- **Web Risk key and switch:** the setting is gone. `services/web_risk.py`
  `WebRiskService` (`state`, `set_key`, `turn_off`), at
  `runtime.moderation["web_risk"]`: the key goes to the vault once, its
  reference to `moderation_link_keys` (`moderation/0003_link_keys`).
- **Automated:** `ReceivedInteraction.automated` is the platform's own statement
  and fills `conv_people.suspected_bot`. x-client must ask for the user field
  `org_only` and pass `automated=user.get("org_only") is True`. The XDK `User`
  model (0.19.0) and X's data dictionary have no "automated" field.

## Still open

- A route and a command for `WebRiskService` (staff-accounts, command line).
- Run the tests and `tests/test_schema_postgres.py` in January: the new
  migrations and SQL functions never ran.

## The watching screens (25 Dec)

`/operations/outcomes`, `/governance/approval-policies`, `/agent/runs` and `/agent/runs/{id}`.
Routes in `api/oversight.py`. A finding goes through `EffectService.resolve_by_person`.
Open: no chat notice for an unknown outcome; a run records no sources; a policy has no
version history, only the `If-Match` check; chat-channel sends are not on the outcomes screen.
Looked at with made-up data against a stand-in server, never against a database.
