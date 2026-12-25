# later-4

The five open lines named for this copy are settled. The record of each is
under "Settled by later-4" in `docs/first-run-open.md`.

## What was wrong

Nothing in the product. An approval that expires while the organisation is
suspended stays expired, and the press sends nothing. The presser is told the
card is not open, because starting the organisation again closes that card.
A reviewer suspended after the card cannot approve.

The catalogue had no reason for six tables. Each now has one in
`INTERNAL_TABLES`.

## What was out of date

The expired-approval test still looked for "you may not decide this request".
The suspended-reviewer test treated every tenant id as an organisation with an
owner. The platform tenant has none. The runtime-repair stand-ins lacked a
stored version, `needs_person`, `person_reason` and `streaming_channels`. The
sign-in test fixed its clock at import.

## What holds

The approval stays expired and nothing is published. A suspended reviewer is
told their membership is not active, and the script's one reply does not leave.
The six tables stay out of the public catalogue, with a reason each. A sign-in
is finished only by who began it, in that session, and an expired one is refused.
