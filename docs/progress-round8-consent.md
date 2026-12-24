# Round 8, set "consent"

Branch r8-consent. Items 1 to 4 of the outside YouTube developer's notes
(`STUCK.md`). Tests: `tests/test_round8_consent.py`. The first run, on the
unrepaired code (51668790500), had 22 failures and 2 passes; the passes are the
controls with no declared limit. Those failures show that the core had no way
to say any of this.

The second run, on the repair (51669479916): 1,340 passed and 1 failed. The
failure was `test_no_module_reads_another_modules_tables`: flows 0017 read
`conv_drafts`. It now asks `kazsocial_reply_is_drafted` (conversations 0042).
**That last commit has had no run on GitHub** (the branch's two runs were used).
The gate's own function, `kernel.gates.join_problems`, finds nothing now and
named the file before; the new SQL function has not been loaded into Postgres.

## What was wrong

1. A floor could only allow or refuse, and a profile's approval setting is not
   replaced when a module is added. An organisation set to `none` sent comments
   no person approved.
2. A module had no way to erase an account's words after its owner withdrew
   consent, and a send that met the revocation only paused the account.
3. Names and handles stayed.
4. No limit on how long content is kept could be declared.

## What holds now

- `FloorVerdict(..., allowed=False, needs_person=True)` asks a person at the
  decision, at the recheck, at the last check before the call and for a claimed
  approval. A policy with no vote does not count. A refusal wins over it, and
  `allowed` True with it is a wrong verdict.
- `ConsentWithdrawn` (a `CredentialsRefused`) from a poll, a send or
  `reconcile` disconnects the account and records `erase_due_at` in one
  transaction, then erases. `Host.erase_account` does the same by hand and
  `Host.erase_due` finishes what was cut short; the worker calls it on its
  maintenance schedule. Each person goes as one reported deleted, then each
  message left as one deleted on its network (conversations 0042).
- A send left unknown on an account whose consent was withdrawn is asked until
  the attempts run out, and staff are told, instead of being returned for ever.
- `NetworkPort.CONTENT_MAX_AGE` clears older words, what was made from them and
  the names of people with no newer message (conversations 0042, flows 0017).
  `build_runtime` and the module check refuse a wrong value.

## Choices

- A withdrawn account is `disconnected`, not `needs_reauth`: a disconnected
  one takes no new message.
- The age is counted from when the message was stored, by the database's clock.
- A platform's limit and an erasing ignore legal holds, as a platform's own
  deletion does.
- `erase_account` by hand does not disconnect.
- `tests/test_runtime_composition.py` named the one maintenance job; it now
  names the three, in order.

## Still open

- Memory made from a message cleared by the limit is kept under a legal hold on
  audience memory, as at expiry.
- The limit clears no publication of ours that answers nothing, and no column
  of a module's own tables.
- A redelivered or edited message can bring words back after the limit; the
  next run clears them again.
- An adapter call of your own (`disconnect`, `deletions`) that raises
  `ConsentWithdrawn` erases only when you pass it to `host.sign_in_needed`.
  A webhook has no way to say it: report the deletions, or call
  `erase_account`.
- Once an account needs a new sign-in, nothing is asked of it, so a later
  withdrawal is learnt only from the operator.
