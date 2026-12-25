# Round 9, set "examples"

What the ninth outside review found in the shipped examples. Not run yet: the
owner's PC runs no tests and the month's GitHub minutes are used up.

- **A Discord button's token was written to the log.** It sits in the path of the
  answer's URL, and only a segment that begins `/bot` was masked. Now any path
  segment that may be a token is masked, in every log line of the HTTP client and
  its libraries, in an exception and in a request's `repr`: 16 characters or more
  with a digit, or 32 of any kind. Long ids are masked with it. A shorter token in
  a path is still logged, and both guides say so.
  An apostrophe in a path no longer ends the search. The details `httpcore` logs
  below a warning are dropped, because they print whole response headers. The
  `repr` of a message from a chat app no longer shows what answers a button.
- **One LINE event with a wrong time could lose the whole delivery,** a deletion
  among it, and one dated far ahead kept a reply window open for years. A wrong
  time, one ahead of now included, now counts as now. An event sent again with a
  wrong time is left out, a deletion excepted: a block would otherwise be set again
  over what the person did since. A number too long to read costs only its event.
- **A redelivered LINE message with a wrong time** is read for a request to stop
  alone; it used to be left out whole.
- **A delivery during which the organisation was suspended, or the account
  disconnected or closed,** is asked for again when something of it was not
  stored. It used to be answered 200 and lost. Intake itself says what kept an
  item out, so a change undone a moment later counts too. A suspended
  organisation's delivery with a withdrawal and a message in it honours the
  withdrawal and is refused, so the message is not taken for delivered.
- **The check's polling stand-in** takes a `withdrawals_only` report.
- **Left, low:** an ordinary path name of 16 characters or more with a digit is
  masked in the metric too. A LINE block without an event id is dropped; LINE
  always sends one.
- **A LINE account in standby passes on a private "stop".** The module reports a
  message with `withdrawals_only=True`: the core reads it only for what it
  withdraws, and stores, answers and counts as intake nothing of it.
