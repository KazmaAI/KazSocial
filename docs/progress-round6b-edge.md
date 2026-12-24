# Round 6b: the edge (webhook entry, signatures, tenancy, identity, connection errors)

Branch `r6b-edge`. Tests: `tests/test_round6b_edge.py`.

## What was wrong, and what holds now

| Finding | Was | Now |
|---|---|---|
| modules-8 | A fixture timestamp in milliseconds or words failed with "rejected its signed webhook". | The check names it: `timestamp` is whole epoch seconds. Guides and starter fixtures say so. |
| modules-9 | A verifier reading `config["now"]` passed the check and raised in production. | The check runs the verifier and parser again without `now` and `secret` in the config and names a raise. The guides show `.get`. |
| modules-10 | A challenge in a POST body and words in the delivery answer could not be built. | `WEBHOOK_CHALLENGE` (`BodyChallenge`) and `WEBHOOK_ANSWER` (`DeliveryAnswer`) in `kazsocial.kernel.webhooks`, run by the core. Proof first: the body's signature, or the account's challenge secret in a named field. |
| modules-11 | No signature over the URL, no HMAC-SHA1 or SHA-512. | `{url}` in the signed template, filled from `RuntimeNeeds.network_webhook_url` / `channel_webhook_url` only; `SignatureScheme.digest` (`SHA1`, `SHA512`). Unknown algorithm, digest, encoding or unit is refused. |
| modules-14 | The guides sent an author to a hand-built registry. | They say `module_config`. |
| isolation-0 | An administrator could remove or suspend the owner. | Migration `tenancy/0010`: revoke, remove and suspend ask one function for every permission taken, for at least as long as the grant runs. Leaving oneself is exempt. |
| isolation-2 | A connection error could quote the password. | None of the driver's text is passed on: our own sentence for the cause, the error's type and SQLSTATE. An unreadable string is said to be unreadable. |
| isolation-4 | Two addresses that fold alike were one person. | `tenancy/0011` and `find_by_email` compare NFC lower case after the folded lookup, and refuse on a difference. |

## Contract changes an author sees

Both guides carry them: the two declarations (`ChannelPort` has
`WEBHOOK_ANSWER` only; its challenges stay with `handshake`), `{url}` and the
`digest` field, the fixture's `url` and epoch-second `timestamp`, and four new check
codes. `revoke` is stricter: a grant that ends can no longer take away one
that does not.

## Choices

- The public address is configuration, https only, `{key}` once, no query: the
  query a request arrived with is not part of the signed address.
- A lookalike address is refused, not given a second user: `email_folded` stays
  unique.
- The server's own error text is dropped too, though only the operator read it:
  a split password can appear in a host or database name.

- Digests are a field of their own: `SignatureAlgorithm` also names the
  outbound webhooks of `events`, whose table holds only its two values.
- `tests/test_diagnostics.py::test_every_code_has_its_own_text` already failed
  on the base (four codes with `{detail}`); those codes now say `takes_detail`.

## After the second reading

| Finding | Was | Now |
|---|---|---|
| modules-10 | A challenge marked by a request header could not be declared. | `BodyChallenge.when_header`: header names and exact text. `when` may be empty when a header is named. The proof still comes first. |
| modules-9 | A verifier that caught the missing `now` passed the check; a parser's own refusal was blamed on the check's settings. | A caught `config["now"]` or `config["secret"]` is named. A raise counts only when the same call passes with the keys back. |
| isolation-4 | The lookalike refusal read "That is already there". | `tenancy/0012` raises `KZ004`: `tenancy.lookalike_address`, its own sentence, without the address. |
| modules-11 | The guides did not name `addressed_as`. | Both show it, for fixtures and tests. |
| modules-10, -11 | `webhook_need_unknown` and `accepted_a_webhook_for_another_address` had no test. | Each has one. |

## At the merge

- Two tests fail on this branch's base, not by its changes, and `r6-guide`
  (35f845c) repairs both: `tests/test_doc_paths.py::test_doc_paths_and_module_paths_exist`
  and the `raised` case of
  `tests/test_round6_guide.py::test_a_call_that_does_not_complete_names_the_client_requests_and_refusal`.
- `kernel/diagnostics.py` conflicts with `r6-guide`: both repaired `{detail}` in
  `note()`. Its `note()` can take the place of `takes_detail`.

## Still open

- RSA signatures and bearer tokens checked against a key set; signatures over
  re-ordered form fields; a body challenge whose answer is computed or differs
  by account. The guide says so at its start.
- `Host.webhook` (by account id) has no address, so `{url}` schemes refuse there.
- A staff channel's challenge that is only a query is answered by `handshake`
  without a proof, as before.
- The module check does not drive a declared body challenge.
- A challenge's `words` are one value for every account, so a platform whose
  confirmation string differs by account (VK) cannot be built yet.
- A verifier that reads `config.get("now", <a fixed value>)` still passes the
  check: `fixtures.sign` signs at the fixture's time, so nothing signed now can
  be offered to it.
