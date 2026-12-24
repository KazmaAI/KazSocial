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
- After a write answered with success, "nothing was done", raised or returned,
  stands only when the last request that can write got a 4xx. A request answered
  4xx did not write, so a permit that ends after a 401 or 429 is a refusal.
- `kazsocial_keep_copy(table, columns)` (conversations 0060): both triggers. The
  runtime role may not call it. The network starter and the Mastodon example
  make the call in their 0001 (nothing is installed anywhere). The check accepts
  the call where it asks for a trigger in the text.
- The copies take no lock of their own: `kazsocial_copy_hold` takes the
  message's id and then its author's, the keys and order of 0045. A person's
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
- A token renewal sent without the flag counts as a write. An answered one makes
  a later failure that is not a 4xx unknown.
- A 3xx answered write counts as written, also a 307 before a refused target.
- A task the adapter starts is held to the call's rules until the permit ends,
  so unrelated work it does in those seconds is held too.
- Not stopped: another HTTP client; a send by GET; a repeat whose body or URL
  differs; a background retry after the permit ended; an adapter that reads a
  lost answer or a 200 error as success.
- X through XDK is not wired. Its transport must ask the guard when it is.
- Copies: nothing clears a copy when a message is edited or its retention time
  passes. A person's deletion does not clear a copy keyed by an id of an edit.
  Triggers written by hand cover content only. Bluesky keeps no copy.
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
- `testing/network.py` was changed (another builder's area): without it the text
  rule refuses a module that only calls the function.

## Tests changed

The triggers written by hand left the starter's 0001. `tests/by_hand_copy.py`
puts them into a copy for the tests that plant a fault in them: five in
`test_module_template.py` and `_wharf` in `test_round6b_check.py`.
`_NOTE_PACKAGES` in `test_schema_postgres.py` names the new triggers, so its two
note tests now run the function, the concurrency one included.
