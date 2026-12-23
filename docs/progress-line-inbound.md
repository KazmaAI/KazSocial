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
