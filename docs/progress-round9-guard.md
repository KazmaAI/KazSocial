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
- `kazsocial_keep_copy(table, columns)` (conversations 0060): both triggers with
  their lock. The runtime role may not call it. The network starter and the
  Mastodon example use it (their 0002). The check accepts the call where it asks
  for a trigger in the text, and its database proof is unchanged.
- Both guides say what is stopped, what is not, and that a person other than the
  author reviews each module. Modules from strangers need a process of their own,
  which does not exist yet.

The journal already runs one action for one effect attempt, and `perform` calls
it once: only a refusal, where nothing left, is claimed again. So one permit is
not tied to one call by any new code.

## Still open

- A correct adapter is refused if it sends the same POST twice without
  `delivers_nothing`: a platform that answers an error with status 200 and asks
  for the same request again, or "not ready yet" the same way. A retry with a
  platform's idempotency key after a lost answer is refused too.
- A token renewal sent without the flag counts as a write. When it gets no
  answer, or the permit ends after it, a send that never left is recorded
  unknown and a person settles it.
- `CredentialsRefused` or `ConsentWithdrawn` raised after a write with no answer
  is recorded unknown, so the sign-in is marked by the next call, not this one.
- Not stopped: another HTTP client; a send by GET; a repeat whose body or URL
  differs; a background retry after the call returned and its permit ended; an
  adapter that reads a lost answer or a 200 error as success.
- X through XDK is not wired. Its transport must ask the guard when it is; only
  a note in `client_xdk.py` says so.
- Copies: neither the function nor hand-written triggers clear a copy when a
  message is edited or its retention time passes. A person's deletion does not
  clear a copy keyed by an id of an edit. Bluesky keeps no copy.
- The starter and Mastodon keep their 0001 (a migration is not edited), so their
  0002 drops what it wrote. Tests that plant a fault in 0001's triggers now
  remove 0002 first: five in `test_module_template.py` and `_wharf` in
  `test_round6b_check.py`.
- `testing/network.py` was changed (another builder's area): without it the text
  rule refuses a module that only calls the function.
