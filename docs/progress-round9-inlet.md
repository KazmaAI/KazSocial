# Round 9, the inlet

Findings 1, 2, 10 and 11 of the review of `36ef485`, the attack on the first
repair, the attack on the second, and the owner's new rule for webhook
addresses. Branch `r9-inlet`. Tests: `tests/test_round9_inlet.py`. **Nothing was
run** (no tests on this PC and no GitHub minutes): everything here is confirmed
by reading only.

## The rule

**One webhook address serves one organisation and one platform,** with any number
of that organisation's accounts of it. Reason: the two earlier repairs divided
one address between organisations and kept finding cases where the division was
wrong. Cost: two organisations cannot share one developer app on a platform that
allows one address per app.

`tenant_routes` already routed a key to one organisation, and `join_webhook` and
`set_webhook_address` already refused another platform. What is removed is
`Host.receive_shared_webhook`, which served several keys at one URL.

## What holds now

- **One holder.** One organisation holds a platform account: a trigger on
  `conv_accounts` and a unique index on the digest (`0045_one_holder.sql`). A
  second is refused naming nobody. So is a connected account with an empty id.
  `needs_reauth`, `restricted` and a suspended organisation still hold;
  `disconnected` does not. Nothing is installed anywhere, so there is no
  contested state, adoption, count, start warning or walk of organisations.
- **A named report** goes to that account when its own secret verified. If that
  secret could not be read or checked: 503.
- **An unnamed report** goes to the account where the address has one. Where it
  has several: a deletion or a block to each that verified, a common-word
  request to stop recorded by each, anything else stored by nobody, with a
  warning that the platform needs an address per account. No module declares
  beforehand that its platform names no account, so a second account is not
  refused at the address, and nothing was added to the contract.
- **Suspended.** `kazsocial_route_state` (`0009_route_state.sql`) answers the
  organisation and whether it is active in one statement. Withdrawals, stops and
  edit retractions are applied and counted; no message is stored.
- **A stop** is recorded through `honour_reports`: an early public one is kept
  by `conv_opt_out_reports`, and a person is found or made and locked by one
  `insert ... on conflict do update`, under the person locks intake uses.
- **Before the connection.** A message the platform dates before the account was
  first connected here is stored with its work cancelled
  (`0046_first_connection.sql`, one trigger on `conv_intake_work`).
- **Time.** One 10 second limit to verify and one 20 second limit for all of an
  account's work, four accounts at a time. A proved challenge answers without
  waiting for the others' cancellation.
- **The database's deadline.** `PoolSettings.statement_timeout_ms` (30 s) was
  declared and never applied. `transaction` (without `timeout_s`) and
  `dispatcher_transaction` now set it, unless the role or database sets one.
- **Housekeeping** as before: 30 seconds for each clearing and each network.

## After the attack on this design

- **An unnamed edit** where the address serves, or has served, several accounts
  takes the old words and pending reply from the message of that id and author on
  each account that verified. The new words are not passed to storage.
- **An edit before its message** is kept in `conv_edit_ids` with its time
  (`0048_withdrawn_before_stored.sql`); the message or an older edit is then
  stored empty, with no work. Edits with unchanged words count too: their words
  cannot be compared with a message that is not there.
- **A once-shared address** is marked on its accounts
  (`0047_shared_address.sql`, `ConnectedAccount.address_shared`); a new address
  clears the mark.
- **Suspended:** storage says how many reports it applied
  (`honour_reports` returns it), and a failed-delivery report is not taken.
- **The statement limit** is the shorter of the configured one and the
  database's; the configured one is now read.
- **First connection** is stamped when the account is first `connected`, and a
  later row of the same platform account takes that time.
- The guides tell a first poll to return everything since the connection.

## Still open

- A suspension that commits while a message is being stored lets it be stored.
- A request to stop from a person with a very long history can exceed the
  account's time on every delivery and never be recorded.
- Nothing is stored until every account of the address has finished verifying.
- The migrator's own connection has no statement limit.
- The tenant-wide expiry and release sweeps each run in one transaction.
- The runtime role may write the holder table directly, past the trigger.
- An identifier with a NUL is stored as if it had none, and a platform id that
  begins with `gone:` is skipped by account erasure.
- A save of an old `needs_reauth` copy can reopen a disconnected account (being
  repaired on `r9-erase`).
- A message dated after A's first connection, redelivered after the account moved
  to B, is answered by both if B connected before it.
- A platform that dates to the whole second may date a message of the connection
  second before it, so it gets no work.
- The Bluesky example dates a message when it reads it, so the date rule cannot
  see that it is old.
- A cancelled task stuck outside the database, and an idle transaction, have no
  deadline.
- The statement limit reaches every transaction: a statement over 30 seconds
  needs `timeout_s`.
- A save from an older copy of a disconnected account can disconnect the current
  one.
- A refused connect may leave what the adapter stored before `save_account`.

## Left for other branches

- `r9-check` (`testing/binding.py`): the signed webhook proof puts two accounts
  at one address. The fixture whose items name no account needs an address with
  one account; the named fixture keeps two. Its stand-in routes need
  `async def resolve_state(kind, key)` returning `(tenant, True)` or `None`,
  in place of `resolve`.
- `r9-erase`: `erase_due` still erases accounts one after another.
- When merging with `r9-erase`: take its `_hold_ids(..., people=...)` call in
  `honour_reports` and drop the `_person_key` line; keep both new fields of
  `ConnectedAccount`; renumber one of the two `0045` migrations.
