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

## C. A challenge had no secret to compare with

**What was wrong.** `accept_challenge(query)` had nothing but the query, so a
verify token could only go in `module_config`, which is not a vault.

**What holds now.** `conv_accounts.webhook_challenge_ref` names the account's
secret. The core hands it to the one `accept_challenge` call, read with
`challenge_secret(config)`; there is no fallback to configuration. A rotated
secret's previous value is accepted as the signing secret's is.

**Not done.** The shipped platform stubs still return None.

## G. Approvals waited for each other

**What was wrong.** One resume handled an organisation's approvals and cards in
turn, so one platform's hanging send delayed every other approved reply up to
the item deadline, and that deadline ended the whole resume.

**What holds now.** `FlowService._resume_completed` runs different accounts at
once, at most one less than the database pool's limit for one organisation. One
account's cards and completions run one at a time, oldest first. An event is
leased only when it is about to run (events 0009, conversations 0027). Each send and each run's
cards have the deadline one intake item has; the worker no longer ends the
resume. A failure starts nothing more for its account, cancels nothing, and is
raised when the others are done. While a send is under way, newly due work is
looked for every second. A switch over the whole organisation starts nothing
more.

Changed test: `test_could_not_tell.py` names the reads where they are now made,
and decides the new one (`kazsocial_due_approval_completions`) as a gate.

**Not done.** As many hanging accounts as the bound still make the others wait
for a deadline. Two processes may run two approvals of one account at once, as
before. At most 1000 due completions are seen at a time.

## F. No call recorded a template

**What was wrong.** Only a row written by hand could be a template, an adapter
got its id and could not learn its name or language, and nothing tied the words
a person approved to the words the platform would send.

**What holds now.** `record_template` records one with its approved wording
(conversations 0028). `FlowService.draft_template` makes the draft and
`send_private` sends it: opt-out, floors, approval and one reply per message
hold, and only the window does not close it. It goes only while the draft says
the recorded wording. An adapter declares `template_name` in `runtime_needs` and
gets the name and language of an approved template of that account.

Stricter than before: a template with no recorded wording sends nothing. Changed
test: `test_runtime_repair.py` records the wording of its two hand-written
templates, and `test_conversations.py` names the option of `draft_template`.

**Not done.** Templates with parameters. No API route or screen. No flow sends a
template by itself. A module floor is not told that an action is a template.
