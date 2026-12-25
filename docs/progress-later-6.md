# later-6

The real pinned-client transport test no longer shares one short deadline. A busy machine can connect before a case that must finish is judged, and the timeout still expires only after the request has left.

## What was built

- `tests/test_runtime_repair.py`: refused, reset, truncated, oversized and redirect use a 10 second deadline. The timeout case uses the same 10 seconds, which is long enough to connect and begin the headers on a busy PC. The server then waits one second past that deadline, so the wait grows with it and the answer comes later. Every case but refused asserts that the server received the body. No other real-client test in this file had a deadline under 5 seconds.
- Earlier on this branch: Instagram's public reply names `conversations.reply` again, and a gate rejects an import that hides a name brought from another place.

## What holds

- `test_a_real_transport_failure_records_an_honest_outcome`: 6 passed, five times, each time with a second copy running beside it (about 40 to 52 seconds a run).
- The structure rules checked 26 and named none of this change.

## Still open

- Nothing from this repair.
