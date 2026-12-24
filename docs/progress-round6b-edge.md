# Round 6b: the edge (webhook entry, signatures, tenancy, identity, connection errors)

Branch `r6b-edge`. Tests: `tests/test_round6b_edge.py`.

## What was wrong, and what holds now

| Finding | Was | Now |
|---|---|---|
| modules-8 | A fixture timestamp in milliseconds or words failed with "rejected its signed webhook". | The check names it: `timestamp` is whole epoch seconds. Guides and starter fixtures say so. |
| modules-9 | A verifier reading `config["now"]` passed the check and raised in production. | The check runs the verifier and parser again without `now` and `secret` in the config and names a raise. The guides show `.get`. |
| modules-10 | A challenge in a POST body and words in the delivery answer could not be built. | `WEBHOOK_CHALLENGE` (`BodyChallenge`) and `WEBHOOK_ANSWER` (`DeliveryAnswer`) in `kazsocial.kernel.webhooks`, run by the core. Proof first: the body's signature, or the account's challenge secret in a named field. |
| modules-11 | No signature over the URL, no HMAC-SHA1 or SHA-512. | `{url}` in the signed template, filled from `RuntimeNeeds.network_webhook_url` / `channel_webhook_url` only; `HMAC_SHA1`, `HMAC_SHA512`. Unknown algorithm, encoding or unit is refused. |
| modules-14 | The guides sent an author to a hand-built registry. | They say `module_config`. |
| isolation-0 | An administrator could remove or suspend the owner. | Migration `tenancy/0010`: revoke, remove and suspend ask one function for every permission taken, for at least as long as the grant runs. Leaving oneself is exempt. |
| isolation-2 | A connection error could quote the password. | None of the driver's text is passed on: our own sentence for the cause, the error's type and SQLSTATE. An unreadable string is said to be unreadable. |
| isolation-4 | Two addresses that fold alike were one person. | `tenancy/0011` and `find_by_email` compare NFC lower case after the folded lookup, and refuse on a difference. |

## Contract changes an author sees

Both guides carry them: the two declarations (`ChannelPort` has
`WEBHOOK_ANSWER` only; its challenges stay with `handshake`), `{url}` and the
two HMACs, the fixture's `url` and epoch-second `timestamp`, and four new check
codes. `revoke` is stricter: a grant that ends can no longer take away one
that does not.

## Choices

- The public address is configuration, https only, `{key}` once, no query: the
  query a request arrived with is not part of the signed address.
- A lookalike address is refused, not given a second user: `email_folded` stays
  unique.
- The server's own error text is dropped too, though only the operator read it:
  a split password can appear in a host or database name.

## Still open

- RSA signatures and bearer tokens checked against a key set; signatures over
  re-ordered form fields; a body challenge whose answer is computed or differs
  by account. The guide says so at its start.
- `Host.webhook` (by account id) has no address, so `{url}` schemes refuse there.
- A staff channel's challenge that is only a query is answered by `handshake`
  without a proof, as before.
- The module check does not drive a declared body challenge.
