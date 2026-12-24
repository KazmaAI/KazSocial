# Progress: line-rebuild (the outside LINE module on the present contracts)

Date: 2026-12-23. Branch `line-rebuild`, cut from `combine` (`d744650`). No file
under `src/kazsocial` and neither guide was changed.

## What was built

`examples/line` was brought over from `outside-line` unchanged, then rewritten:

- No state in the adapter. Follow, unfollow and unsend are `EVENT_EFFECTS`, a
  message is in `UNBLOCKING_KINDS`, the signature is checked against
  `webhook_secret(self.config)`, and the reply token is `content.reply_token`.
- `send_private`: reply while the token is `ready`, otherwise push with
  `X-Line-Retry-Key` set to the journal's effect id. A rate limit raises with
  `not_before`; a failed read raises `could_not_tell`.
- No `runtime_needs`: nothing was needed. No table of message text: the core's
  tables hold it and clear it.
- Profile: open circuit, public and private approval required, two notices.
- Floors: answer only, 5000 characters, not to a person who blocked.
- Every LINE fact names its page and the date 2026-12-23 (`TERMS.md` and the
  adapter). No real LINE content; the one signature vector is the one on
  LINE's verify-signature page, as the outside module had it.
- `examples/line/STUCK.md` is the outside developer's text, unchanged.

Tests: `tests/test_line_example.py` (normal suite, needs Docker or
`KAZSOCIAL_TEST_DATABASE`) runs `examples/line/tests` and
`python -m kazsocial.testing line.network` in subprocesses. The module is not
installed: a `dist-info` in a temporary folder gives its entry point, so no
other test sees it. `examples/line/tests/test_runtime.py` is the whole path on
a new database: card, approval, one reply with the token once; expired token
and push; unsend; block and follow; second account; forged signature; rate
limit.

## Choices, each the stricter one

- `0001_notes.sql` was replaced by `0001_accounts.sql`, not added to: the file
  arrived on this branch with the rewrite and no database had applied it.
- The account's reply window is `timed`, 7 days from each message: a push to
  someone who is not a friend is promised only that long.
- Only LINE's exact 400 "Invalid reply token" on the reply path goes on: it
  raises `reply_token_invalid` with `not_before` now, so every gate is asked
  again and the rerun, its token spent, pushes. Any other 4xx is refused.
  Test: `test_a_rejected_reply_token_goes_on_as_one_push`.
- LINE names no wait after a 429. The module waits 60 s for the rate-limit
  message (`line_rate_wait_s`), and refuses any other 429, a monthly quota
  among them.
- In `standby`, messages and follows are ignored; blocks and unsends are kept.

## The 19 items of STUCK.md

"Test" names are in `examples/line/tests/test_runtime.py` unless said.

| # | Item | Now | Proof, or what is left |
|---|---|---|---|
| 1 | Unsend not honoured | gone, but for the gap under "What an unsend or block cannot stop" | `test_an_unsend_erases_and_nothing_is_sent` |
| 2 | Wired send needs `for_check` | gone (guide names it) | `test_the_module_check_passes` (root test). Left to do by hand: a stand-in `database` and `secrets`, shaped like the sessions the adapter calls |
| 3 | No way to a running system | gone | `World.build`: `start`, `prepare_runtime_role`, tenancy and vault calls, `build_runtime`. See new findings A and B |
| 4 | `reply_now` fails for a private module action | gone | `test_reply_now_with_the_modules_own_action` |
| 5 | A private reply needs no person | gone | every path test: the card comes first, the flow is `automatic`, nothing is sent before the press |
| 6 | Guide said to leave the private send option out | **partly there** | The guide now says to list it, and it works. But the module check still prints "'conversations.approval.send_private' is not wired yet. Turning it on does not put it in force." A developer has to ignore that notice: without the option the send is refused |
| 7 | `closed` circuit stops every answer | gone | shipped profile is `open`; `World.build` applies it as it is |
| 8 | "Do not call `reveal`" wrong | gone | the path test's chat channel runs on `BuiltinVault`, which has no `reveal` |
| 9 | `add_module` took a profile `channels` does not ship | gone | `World.build` adds `channel.telegram` with `add_module("channels", options_on=...)` |
| 10 | Reply tokens have nowhere to live | gone | `test_a_flow_asks_then_replies_once_with_the_token`, `test_an_expired_token_uses_push` |
| 11 | One secret per process | gone | `test_a_second_account_has_its_own_secret_and_token` |
| 12 | `PRIVATE_ACTIONS` not mentioned | gone | guide; `test_reply_now_with_the_modules_own_action` |
| 13 | Network `SIGNED_WEBHOOK` keys | gone | guide and starter; `test_the_module_check_passes` |
| 14 | Floors see no state | **partly there** | A block is seen (`test_floors` in `test_module.py`). "Storage needs a notice" still cannot be a floor: a floor is shown no fact about notices, so it stays a profile notice |
| 15 | One config mapping for all | gone | `module_config` in `World.build` |
| 16 | Follow and unfollow mean nothing | gone, with the same gap | `test_a_block_stops_an_approved_reply_and_a_follow_lifts_it` |
| 17 | Adapter lacks the effect id | gone | `test_an_expired_token_uses_push`, `test_a_rate_limit_waits_and_then_sends`. It is `content.extras["effect_id"]`, untyped, and neither guide mentions it |
| 18 | `@pure` `receive` had to keep state | gone | the adapter has no attribute of its own |
| 19 | `reply_now` returns `None` | gone | `test_reply_now_with_the_modules_own_action` asserts `ApprovalPending` |

## What an unsend or block cannot stop

An unsend, erasure, block, opt-out, restriction or suspension is read once more
after the reply token is taken, in one statement
(`kazsocial_dispatch_revoked`, `tests/test_round4_send.py`). An erased token stops
the send and does not fall back to a push. No lock is held across the platform
call, so one that commits after that read is not seen: while the adapter reads
its own access token and writes the request, and while the request travels. A
request that has left cannot be called back.

## Found while rebuilding, not fixed (core and guides are not this builder's)

- **A. The guide's `add_module` example is wrong.** Both say "With a database,
  both are its transaction" and show `async def query`. `add_module` is not
  async and calls `query(sql).strip()`, so an async `query` fails. Read the two
  texts first and pass a plain function (`World.build`).
- **B. There was no public way to find a message by the platform's id.**
  Repaired: `ConversationStorePort.interactions` is wired on Postgres (pages of
  at most 200, newest first by the platform's time, migration
  `0018_interaction_listing`) and the port has `interaction_by_external_id`.
  Both clear words whose time has passed before returning them. The in-memory
  store stays a stub. The path test uses the new method, no SQL. Neither
  method is in the guides' generated contract tables.
- **C. The module check reads SQL comments.** A migration whose comment holds
  the word `text` is taken to keep content, and `no_sql_trigger` and
  `no_on_network_deletion` are reported. Reword the comment.
- **D. An adapter option marked `WIRED` makes every method wired.** Each
  method with no platform call then needs its own stub option, or the check
  reports "a wired method raised NotWired" for eleven of them. A stub class
  option instead prints "'line.network' is not wired yet" for a network that
  runs.
- **E. A platform whose tokens come from its console has no connect call.**
  The account is saved with `runtime.store.save_account` and the token
  reference with the module's own port (`save_token_ref`).

## Not checked

- No live LINE account. The simulator is the only platform.
- `reconcile` is a stub: an unknown push stays for a person, though LINE's
  retry key would allow a safe repeat.
- The whole suite and `tests/test_module_template.py` were not run.

## Follow-up: publications whose record was not written

`ConversationStorePort.settle_publications` (conversations, migration
`0019_publication_repair`) gives a `pending` or `outcome_unknown` publication
the settled answer of its journal effect. `FlowService._lease_reconciliations`
calls it, which `Host.reconcile_due` runs for each organisation beside the
units. A failed read of it holds no send back: it is in the "aside" tables of
`tests/test_could_not_tell.py`. No SQL joins the two modules: the
store reads its own table and asks the journal through `EffectJournalPort.get`,
which it never writes. A pass looks at no more than 100 publications, the
longest unseen first, writes one per transaction under a row lock, and does not
raise.

- `done`, `reconciled_done`: published, with the journal's external id.
- `refused`, `reconciled_absent`: failed. `abandoned`: unknown.
- `pending`, `running`, `unknown`: left alone. An `unknown` effect is not
  settled, so its publication can stay `pending` until someone settles it.
- An earlier attempt under the same effect is `failed`: a later one starts
  only when the earlier provably did nothing.
- An external id another publication of the account holds stays with it.

Not done: `publication_by_external_id` is still not wired on Postgres, and a
platform deletion changes interactions only, never a publication.

