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

## Known limits

- A message dated after A's first connection, redelivered after the account
  moved to B, is still answered by both if B connected before it.
- A platform that dates a message to the whole second may date one sent in the
  second of the connection before it: it gets no automatic work.
- A first poll that returns history now stores it without work.
- A suspended organisation whose only withdrawal is a request to stop in the
  organisation's own words answers 401, though the stop is applied.
- A cancelled account task that is stuck outside the database is not bounded;
  inside the database the statement deadline ends it. An idle transaction has no
  deadline (`idle_in_transaction_timeout_ms` is still not applied).
- The statement deadline now reaches every transaction of the product: a job
  whose one statement needs more than 30 seconds must pass `timeout_s`.
- A save from an older copy of a disconnected account can disconnect the current
  one (`store_sql.save_account`; older than this round).
- A refused connect may leave what the adapter stored before `save_account`.

## Left for other branches

- `r9-check` (`testing/binding.py`): the signed webhook proof puts two accounts
  at one address. The fixture whose items name no account needs an address with
  one account; the named fixture keeps two. Its stand-in routes need
  `async def resolve_state(kind, key)` returning `(tenant, True)` or `None`,
  in place of `resolve`.
- `r9-erase`: `erase_due` still erases accounts one after another.
