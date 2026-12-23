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
