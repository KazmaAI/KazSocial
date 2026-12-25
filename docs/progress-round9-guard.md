# Round 9: the core stops a careless module while it runs

Decided by the owner: the core itself stops a careless module's mistakes at run
time. It need not stop a harmful one. Nothing here was run: no test, database or
Docker is allowed on this PC. It was traced by reading.

## What was wrong

Three mistakes the module check could not prove without guessing: an adapter
that sends twice under one permit (or retries a send that got no answer), one
that sends after its permit ended, and copy triggers that take no lock, so a
copy and a deletion pass each other.

## What holds now

- `kazsocial.kernel.callguard`: a guard per permitted call, opened in the one
  place an adapter receives a permit (`flows/services/dispatch.py`,
  `perform_network`) and asked by `PinnedHttpClient` before each request leaves.
  No write after the permit ended, none after a write with no answer, and an
  answered write does not leave again. A read is held to the permit only.
- What the guard refused is remembered: such a call is recorded refused (nothing
  left) or unknown, never sent. After a write with no answer, a refusal the
  adapter raises or returns is recorded unknown.
- `OutboundRequest.delivers_nothing`: for a POST that delivers nothing (token
  renewal, status query).
- Once any request that can write was answered with success or a redirect,
  "nothing was done", raised or returned, is never believed. An upload or other
  preparation says `delivers_nothing=True`. Only a 307 or 308 the client follows
  with the same request takes the target's answer. A request answered 4xx did not
  write, so a permit that ends after a 401 or 429 is a refusal.
- A cancel before the whole answer was read is a lost write. The last look before
  the headers leave refuses a write after a lost answer too.
- After the call returned, a task the adapter left behind may read and never
  writes with that guard, before or after the permit's end.
- A `DONE` with no write seen by the guard is logged, no more (X's client does
  not pass here yet; the simulators are logged too).
- A copy with words is taken only for a stored message on an account that is not
  closed. The copy's hold takes the account's row for share first. The module
  check's deletion proof and row-security row now store the message first
  (`testing/deletion.py`, `testing/check.py`). Neither the starter nor the
  Mastodon example has code that writes a copy.
- A column named twice is refused.
- The migration is conversations `0050_keep_copy.sql`. On this branch 0046 to
  0049 are missing, so the gate for consecutive migration numbers
  (`test_module_tables_are_owned_secured_and_linked_downwards`) fails until the
  branches are joined.
- No shipped example sends in several steps with a POST that only prepares.
- `kazsocial_keep_copy(table, columns)` (conversations 0050): both triggers. The
  runtime role may not call it. The network starter and the Mastodon example
  make the call in their 0001 (nothing is installed anywhere). The check accepts
  the call where it asks for a trigger in the text.
- The copies take no lock of their own: `kazsocial_copy_hold` takes the
  message's id and then its author's, the keys and order of 0049. A person's
  deletion already holds the author's. An earlier message of an erased author
  gets no copy, also after they came back.
- The Mastodon example returns `EffectResult`.
- When the send ends unknown because a write may have delivered, what the
  adapter said still holds (`loop.py` reads the cause of `DeliveryUnknown`):
  `ConsentWithdrawn` closes the account and `ContentGone` clears the message in
  the note's transaction, and `CredentialsRefused` marks the sign-in. Tests:
  `tests/test_round9_guard_said.py`.
- Both guides say what is stopped, what is not, and that a person other than the
  author reviews each module. Modules from strangers need a process of their own,
  which does not exist yet.

The journal already runs one action for one effect attempt, and `perform` calls
it once: only a refusal, where nothing left, is claimed again. So one permit is
not tied to one call by any new code.

## Still open

- A correct adapter is refused if it sends the same POST twice without
  `delivers_nothing`: parts of a file with the same bytes, a status asked again,
  a platform that answers an error with status 200. A retry with a platform's
  idempotency key after a lost answer is refused too.
- A token renewal sent without the flag counts as a write: an answered one means
  the call can no longer be refused.
- A long-lived task first started inside a send can never write. It is told to
  start outside a send.
- Not stopped: another HTTP client; a send through a module's own queue or
  worker; a send by GET; a repeat whose body or URL differs; an adapter that
  reads a lost answer or a 200 error as success.
- X through XDK is not wired. Its transport must ask the guard when it is.
- `CredentialsRefused` marks the sign-in only after the journal's row, so a crash
  between them leaves it unmarked.
- The Mastodon example lacks `ACTION_METHODS`, and `_fetch` returns its own page
  instead of `FetchResult`: it does not pass the module check's binding. Its
  journal test here calls the adapter directly and proves neither.
- Copies: only of received messages, so none of the organisation's own posts.
  Nothing clears a copy when a message is edited or its retention time passes. A
  person's deletion does not clear a copy keyed by an id of an edit. Triggers
  written by hand cover content only. Bluesky keeps no copy. An id the core
  stored as `unreadable:` has no SQL form, so a copy goes under the stored id.
- Deadlocks left, which Postgres ends: a module's update of a copy without
  `kazsocial_copy_hold` (row, then lock), and a module's transaction that writes
  copies of several messages in another order than the core's. The guide says
  how to avoid both. When the core's transaction is the one ended, its work is
  done again: intake does not move its cursor and a webhook fails, so the
  platform's report is read again; an erasure keeps `erase_due_at`; a send's
  note is tried once more; an operator's erasure is asked again.
- Write copies at read committed. A stricter isolation can miss a deletion it
  waited for. A unique index on a cleared column that takes no NULL stops an
  erasure; the guide says not to make one.
- `testing/` was changed (another builder's area): the text rule accepts the one
  call, and the proof stores messages before copies.

## Tests changed

The triggers written by hand left the starter's 0001. `tests/by_hand_copy.py`
puts them into a copy for the tests that plant a fault in them: five in
`test_module_template.py` and `_wharf` in `test_round6b_check.py`.
`_NOTE_PACKAGES` in `test_schema_postgres.py` names the new triggers, so its two
note tests now run the function, the concurrency one included.

Second review: `test_deletion_proof.py`'s made database accepts the insert of a
stored message. In `test_round9_guard.py` an upload before a refused create is
now marked `delivers_nothing`, a left-behind task is refused instead of let
through, and the database tests store their messages first. The note tests of
`test_schema_postgres.py` store message 42, and `apply_sql` there has a time
limit.

## The joined review (both halves)

- Before a delivery write leaves, the HTTP client awaits the question the flow
  service gave the guard (`callguard.during(permit, still_allowed)`): the
  hand-off's own reads (organisation, approval lapsed or expired, the governor's
  recheck, the dispatch check). No answer, an error or five seconds refuses.
  A guard without a question allows no delivery write. The module check answers
  yes.
- A credential is no part of a delivery's identity. A status that is no 4xx,
  success or redirect leaves the write unknown.
- `security.ports.safe_url` is what logs, the metric and repr show. Discord
  encodes its path components.
- The module check counts a send with `callguard.writes`. A `NotWired` approved
  template is reported and the unavailable one still tried.
- The check writes a probe row and its stored message from one set of values, on
  the module's account, and its role holds on `conv_accounts` what the runtime
  role holds.
- `EVERY_ACCOUNT` is in `conversations.ports`.

Open: a write through anything but `PinnedHttpClient` is not asked about (X's
client, when wired, must await `Departure.ask`). Between the answer and the
headers leaving something can still change. A module whose `external_id` is not
text, or whose CHECK constraint refuses the check's made-up ids, is not placed
without `fixtures.ROWS`.

## Second review, the sending half: the part done first

- The approved template's trial takes a refusal as the ordinary trial does,
  raised or returned (`_said_no`, `_kept_by_refusing`), and reports a write
  before it. The unavailable template's trial needs an explicit refusal.
- A delivery's identity leaves out credentials only. `access_token` and the
  other names that always mean one are left out everywhere, a bot token only in
  its `/bot<number>:<secret>` form. `token`, `secret`, `sig` and `signature`
  are left out only when the request shows no other credential, or repeats
  the value in `Authorization`.
- The six tests the review said would fail are repaired, and the observers of
  lock waits in the round 9 tests use a connection of their own, with a time
  limit.

Open: a request that signs in twice, by `Authorization` and by another value in
`token` or `signature`, would go again after that value is renewed. A request
with no credential of these kinds whose `token` names an operation is still
taken for the same delivery, and refused. The rest of the review waits for its
design.

## The simpler design, rule 1: one final question

- `kazsocial_send_stopped` (flows 0019) answers in one statement what ends the
  right to send. `still_allowed` asks nothing else, and it is the hand-off's
  last look. It replaces the hand-off's `kazsocial_dispatch_revoked` call and
  the six separate reads `still_allowed` made.
- One rule each, in SQL: the stop switches (`kazsocial_stop_covering`,
  governor 0032, also the governor's own check), a private send's window or
  template (`kazsocial_private_open`, conversations 0060, also the check before
  the permit), the flow's status and approval setting (no longer compared in
  Python).
- Crisis mode, the circuit and the module and option switches are in the same
  statement as a comparison: `kazsocial_send_settings` (governor 0032) is read
  before the governor is asked and again with the last question. A difference
  holds the send and the governor decides anew, so no rule is written twice.
  The code has no half-open circuit: one that admitted this send and has not
  changed lets it go.
- Not asked again after the hand-off: floors, quiet hours, blackouts, caps and
  quotas (the circuit's daily limit too), subjects, moderation, the flow's
  conditions, a newly required approval, and a circuit's groups and members
  changing.
- It calls `kazsocial_platform_noted`, which rule 2 adds. Without it the
  function loads (plpgsql) and every send is refused, so this branch sends
  only once joined.

