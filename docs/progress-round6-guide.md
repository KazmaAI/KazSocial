# Round 6: what the guide and the module check did not say

Source: an outside developer's notes on building a Matrix module from the guide
alone. Items 5, 6 and 10 are framework changes and are not part of this record.
Tests: `tests/test_round6_guide.py`.

## What was wrong, and what holds now

- **14, 17.** "does not complete against its own simulator" meant the check's
  stand-in, and named no request and no reason. The check now names whose client
  answered (its stand-in, or `for_check`), each request's method and path (no
  query, header or body), and the refusal's code and detail, in both languages.
  A raised refusal and a failed intake say the same. The guide says one
  `HTTP_ANSWER` answers every request. `for_check` already allowed a client with
  different answers: the network starter now has `PlaceAnswers`.
- **13.** The terms problem's "what to do" names the profile and what each notice
  lacks (the problem line stays the built-in validator's own sentence). The
  guide shows one complete notice.
- **1.** Deleting `simulator.py` broke `tests/test_module.py`. Each starter now
  has `tests/test_simulator.py`, deleted with the simulator.
- **2.** The guide now says what intake may write: only what the account cannot
  receive without and no person can see. It does not accept an invitation: the
  stop switch does not hold polling and an adapter cannot read it.
- **3, 4, 11, 15.** Said where an author looks: `BLOCKS` and a waiting reply,
  an unreported deletion, the first poll and a refused cursor, the `failed`
  publication of a refused send.
- **7, 8.** A module never sends an unknown outcome again. `reconcile` gets no
  conversation: the journal record is listed, and the way to keep the id.
- **9.** A per-account value that is not a secret goes in the vault
  (`demo_account_value` in the network starter).
- **12.** A profile is one file. An organisation with its own server records
  its reading in a tenant setting a floor requires.
- **18.** `ReceivedInteraction`, `OutgoingContent`, `ConnectedAccount` and
  `EffectRecord` are generated tables.

## Still open

- There is no journaled, switch-checked way for a module to join a conversation.
  A platform that receives nothing before an accepted invitation needs a person
  to accept it. This is a framework decision.
- The guide's rule on intake writes is not enforced by the module check.
- The stub check still reports "sent before raising RefusedBeforeEffect" for a
  wired method that reads and then refuses, and its own "a wired method raised"
  line names no request (`options/gates.py`). The runtime check's line does.
