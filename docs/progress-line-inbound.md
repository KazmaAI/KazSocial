# LINE inbound: what platforms report that was not wired

Branch `line-inbound`, cut from `combine` at ccef151. Items are from
`examples/line/STUCK.md` on branch `outside-line`. Tests:
`tests/test_inbound_events.py`.

## Item 1: a platform's deletion is recorded while running (STUCK 1)

- A network declares the report kinds that are events in
  `NetworkPort.EVENT_EFFECTS`. A deletion is a `ReceivedInteraction` of a kind
  declared `EventEffect.DELETES`, whose `external_id` is the deleted message.
  `receive` and `fetch_new` keep their signatures. The default is no events.
- `mark_content_deleted` is wired. `advance_intake` writes the tombstones in
  its own transaction, so a failed write moves no cursor. The existing triggers
  clear the text, close drafts and cards, and tell staff.
- A deletion that arrives first wins: its message is stored without words and
  its work is cancelled. A transaction lock per message id keeps a deletion and
  its message, on two workers, from missing each other.
- A webhook for an account that is off still records its deletions: the
  platform is told the delivery arrived, so it will not send them again.
- Changed test: `tests/test_could_not_tell.py` gains the lock's line
  (`store_sql._hold_ids<store_sql.advance_intake|?`) in two tables, as a new
  statement on the intake path. No existing line changed.
- Not done: a deleted or erased person reported by `receive` (only messages).

## Item 2: follow, block and the like are events (STUCK 16)

- `EventEffect` is `nothing`, `blocks`, `unblocks` or `deletes`. An event
  starts no draft and creates no interaction or intake work. Only a kind the
  module declares is an event; an undeclared kind is a message and must be
  registered.
- `NetworkPerson.blocked_us` is kept by the store (migration 0015). Saving a
  person does not change it. The newer platform time wins; a block wins a tie;
  a time in the future counts as now.
- A newer message clears a block only for kinds in
  `NetworkPort.UNBLOCKING_KINDS` (empty by default).
- The Host drafts nothing for a blocked person. An account that is off still
  records blocks and deletions, never unblocks.
- New port method: `ConversationStorePort.apply_events`.

## Item 3: each account verifies with its own webhook secret (STUCK 11)

- `ConnectedAccount.webhook_secret_ref` (migration 0016) holds the vault
  reference. A module saves it with the account; saving without one keeps it.
- `verify_webhook(headers, body)` keeps its signature. A verifier reads
  `webhook_secret(self.config)`, which inside `Host.webhook` is the account's
  secret, for that call only, and otherwise `config["secret"]`. A module that
  reads `config["secret"]` itself works as before, but ignores the account's.
- Nothing is cached. `SecretStorePort.resolve_accepted` gives the current value
  and, in the built-in vault, the one before it until it is destroyed
  (`destroy_version`). That is the whole acceptance rule: **the old secret is
  accepted until someone destroys it**, or until the next rotation.
- A secret that cannot be read raises `CouldNotTell`.
- `runtime` now declares `security` in `requires`.
