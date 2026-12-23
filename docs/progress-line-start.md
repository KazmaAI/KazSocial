# Progress: line-start (from an empty database to a reply)

Branch `line-start`, cut from `combine` at ccef151. Items from the outside
LINE module's record (`examples/line/STUCK.md` on branch `outside-line`).

## 1. A profile that can run its own path (STUCK 7, 6)

- The network starter's circuit is now `open`, with approval still
  `required`, and a notice that says so. `closed` and `allowlist` stay
  available to an organisation; no built-in profile changed, and `add_module`
  still never changes a circuit setting an organisation has.
- The module check refuses a module profile whose circuit is `closed` or
  `allowlist` when the module binds an answering action. Code
  `circuit_admits_nobody`; it names `governor.circuit.default` in both
  languages.
- STUCK 6 (the guide telling the author to leave the private send option
  out) does not reproduce: the guide already says to turn on every bound
  action's option, and `bound_action_off` refuses a profile that leaves one
  off.
- `examples/mastodon` is unchanged: its `kinds.py` binds no
  `ACTION_METHODS`, so the rule does not apply.

## 2. From an empty database to one approved reply (STUCK 3, 8 in part)

- `scripts/first_reply.py`, printed whole in both guides (`python script`
  fence). `tests/test_empty_to_reply.py` checks both guides print it and runs
  the printed text against a new database, the built-in `x.network` simulator,
  a stand-in chat app and a stand-in model.
- Writing it found that the built-in Telegram channel could not work with the
  built-in vault: it called `reveal`, which `SecretStorePort` does not have.
  It now calls `resolve` when the store has it (`channels` is not listed for
  any builder). A store with only `reveal` still works.
- The brief's names `SealingVault` and `LocalKeyManager` do not exist. The
  script uses `BuiltinVault.put` with `master_key_path`.
- The script uses `runtime.start()`, not one `worker.pass_once()`: a pass runs
  one unit an organisation, and a webhook's wake can be that unit.

## Needed from others

- tenancy and identity: public writes for an organisation, workspace, user,
  member, role and role grant. The script and both guides mark that raw SQL
  temporary.
- networks.x and runtime: `x.network` needs `store`, `journal` and `flows`
  in its config, which exist only after `build_runtime`, so the script sets
  them on the built adapter.

## 3. Each adapter's own configuration (STUCK 15)

- `RuntimeNeeds.module_config` and `build_registry(..., module_config=)`: by
  module id, or by network or channel id, which wins. Refused: a key that
  names nothing installed, an entry that replaces `settings`, and
  `module_config` given with a built `registry`. The shared mapping is as
  before, so existing modules are unchanged.
- Keys by adapter as well as module because the built-in chat adapters all
  belong to the one module `channels`.
- Not isolated: the module check still merges every module's `for_check` into
  one mapping. It holds stand-ins only.

## 4. Names a module author needs (STUCK 2, 8, 9, 12, 13)

- Both guides now say what `for_check` is and which keys the check supplies,
  what `PRIVATE_ACTIONS` is, that a network uses `SIGNED_WEBHOOK` too, and
  `resolve` / `value.reveal()` / `reveal_connection`. The network starter has
  an example `fixtures.py`.
- "does not complete against its own simulator" now names the adapter file
  and method, and carries its code.
- `add_module` refuses a named profile for a module that ships none, as the
  database already did. Changed tests: two in `tests/test_profiles.py` now say
  the module ships their made-up profile;
  `tests/test_guide_answers_mastodon.py::test_a_polling_network_is_not_asked_for_a_signed_webhook`
  removes the starter's new example before expecting "no signed webhook
  fixture".

## 5. Signed malformed bodies reach `receive` (from the last review)

- `fixtures.py` may define `sign(body: bytes) -> dict[str, str]`. The check
  signs each hostile body with it, after setting the fixture's secret and
  clock. Required when a network's option is wired and `INTAKE` is `webhook`
  (code `no_webhook_signer`); optional for a channel. Without it a channel is
  checked as before, with the fixture's own headers.
- Every webhook report now carries a code.
- The network starter's `fixtures.py` has a `sign`.

## For the other owners

- approve: `governor.public_approval` does not cover a private send. With the
  starter's open circuit, a flow with automatic approval answers a private
  message with no person. Both guides say so.
- examples/bluesky (OpenCode): the check now refuses its profile,
  `circuit_admits_nobody`. `governor.circuit.default` must be `open`, with a
  notice that says what that admits. Its guide and tests that expect `closed`
  need the same change.
- examples/slack: nothing needed.
- Not run: the whole suite, `tests/test_module_template.py`, and the shards of
  `tests/test_could_not_tell.py` (no read was added; the Telegram channel's
  secret read changed from `reveal` to `resolve`).
