# "Could not tell" is not "no"

Date: 2026-12-23. Branch: `could-not-tell`, cut from `combine` (`0e45131`).

## The rule

A read that failed never ends work for good, never releases a person's text and
never counts as an answer. It also never permits a send.

## What was built, one commit each

| Commit | What |
|---|---|
| `5302fc5` | A failed read is kept apart from a refusal from intake to send |
| `e923469` | Asking about unsettled sends runs beside the worker's units |
| `c2958af` | `effects.resolve_by_person`: a member records what they found about an unknown send |
| `4598050` | A legal hold is released, never deleted, and never narrows |
| `200105c` | `profiles.settings.change`: one setting is changed after its profile |
| `dcbc28a` | Staff are told why a reply with an erased source is not sent |

## 1. A failed read

`could_not_tell` and `is_answer` in `storage/ports.py` name the two results.
A governor deny for a failed read carries `Decision.unread`. The flow raises
`CouldNotTell` instead of recording a refused run. The drain gives the claim
back without using up its attempts. A waiting reply stays approved and its
completion is deferred without counting. A send that stopped on a read leaves a
journal row with no finish time and a `could-not-tell:` detail, which the next
delivery claims again. A stop switch that could not be read (`scope` `unknown`)
is the same case.

`tests/test_could_not_tell.py` fails each database read on the path, one at a
time, for an automatic private reply, a public reply up to its card, and an
approved reply. Its tables give every read one decision, and a new read fails
the test.

It is slow one walk after another, and the time is database round trips: nothing
sleeps (SQL moves the waits), an organisation takes about 0.3 s to build, and
turning commit flushing off changed nothing. So each path is split by read point
into eight shards, 24 tests in all. One process for each shard, six at a time,
each with its own database, took 53 to 89 s a shard and 324 s in all on this
machine. With six shards they took up to 166 s when it was busy. A read is failed from its first and second occurrence;
`KAZSOCIAL_TELL_OCCURRENCES=4` raises that, and was not run on the final code.

It was checked to still catch: with `check_circuit` answering a plain deny for a
failed read, four of the then 18 shards failed across the three paths.

## Merged with `combine` (`bbd82f6`)

In `decide.py` a failed read of the action's visibility is unread; the stored
answer `unknown`, and one that does not match the registry, stay refusals. The
desk now raises on a failed read, so its reads are in the gate table. X's floors
add reads of the interaction and of its runs, and the table names them.

The sweep then found one more: a read that failed inside the card's effect was
recorded as an unknown send, and an unknown card is never sent again, so one
fault lost the card until the request expired. `channels/services/desk.py` now
refuses before the effect (`channel_unreadable`), and the card is tried again.
That file was outside this branch's first brief; it is its own commit.

## Choices, each the stricter one

- A read that stays broken is retried for ever, with a growing wait. An
  intake item drafts again on each try, so unused drafts can collect.
- A drain that could not tell leaves the attempt count as it was. Its growing
  wait has its own number (`conv_intake_work.unread_tries`), up to an hour.
- An exception from an adapter's check that is not a KazSocial error counts as
  "could not tell", not as a refusal.
- A closed chat desk (`channels.desk`) no longer ends a waiting run at once.
  The run waits until the request expires.
- Only an effect the flows module asks about can be resolved by a person. An
  unknown approval card cannot.
- A setting that the applied profile names can only be made stricter than the
  profile's own value. Loosening it needs another profile. A negative number is
  refused.
- A released legal hold is not reopened. A new one is placed.

## Contract changes

- `ConversationStorePort.release_intake_work` takes `keep: bool = False`.
- `Decision.unread` is new.
- A failed connection raises `StorageUnavailable` (a `ConfigError`).
- A network adapter lets `SettingRefused` with `setting_unreadable` leave its
  send. Both developer guides say so.
- `Host.reconcile_due` is no longer part of a unit. `RuntimeWorker.reconciled()`
  waits for the asking that runs now.
- `EffectJournalPort.resolve_by_person`, `SettingChanger`, and
  `PostgresSettingsStore.set_setting` (organisation scope only).
- `runtime` requires `storage`; `flows` and `tenancy` require `audit`.

## Test changes

- `tests/test_runtime_repair.py` and `tests/test_send_records.py`: the helpers
  that run one pass now wait for the asking it started.
- `tests/test_text_survival.py`: its helper released a hold with only a time,
  and now says who and why.

## Known debts

- Asking about an unsettled send still counts an ask on which a later read
  failed, so a long fault can end the asking. The send stays unknown, staff are
  told, and a person can resolve it.

- The audit log's port and service are still stubs. The two new changes write
  entries with `kazsocial_audit_append`; nothing verifies the chain yet.
- A retention policy with `deletion_wins` still overrides a legal hold. That is
  the policy's design, and the policy row can be changed.
- `LegalHoldService.place` and `release` are still stubs. The rules are in the
  database.
- The setting change reads the applied profile in one transaction and writes in
  the next. A profile applied between the two is not seen.
- Nothing in a chat app, page or API calls `resolve_by_person` or the setting
  change yet.
- `test_a_small_pool_drains_every_organisation_once` sometimes sees an item
  handed twice when many test databases share the machine: the database's clock
  jumps forward (6.95 s was measured) and the 0.6 s lease ends. `combine` and
  this branch run at the same moment failed alike (11 and 12 items).
- `tests/test_send_path.py::test_the_transport_says_not_sent_or_may_have_been_sent`
  fails on this machine, on `0e45131` as well (a 0.2 s time limit in
  `security`).
