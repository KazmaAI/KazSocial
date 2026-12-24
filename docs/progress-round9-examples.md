# Round 9, set "examples"

What the ninth outside review found in the shipped examples. Not run yet: the
owner's PC runs no tests and the month's GitHub minutes are used up.

- **A Discord button's token was written to the log.** It sits in the path of the
  answer's URL, and only a segment that begins `/bot` was masked. Now any path
  segment that may be a token is masked, in every log line of the HTTP client and
  its libraries, in an exception and in a request's `repr`: 16 characters or more
  with a digit, or 32 of any kind. Long ids are masked with it. A shorter token in
  a path is still logged, and both guides say so.
- **One LINE event with a time near the year 9999 lost the whole delivery,** a
  deletion among it. Such a time now counts as no time: a message with it is not
  read, and a deletion or a block is honoured as of now.
- **Open: a LINE account in standby** does not pass on a private "stop". It needs a
  report the core only reads for what it withdraws.
