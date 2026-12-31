# Connecting accounts from the browser (branch web-connect)

25 December 2026. The accounts page connects Instagram, Messenger and WhatsApp
through `api/connect.py` and each platform's `start_connect` and `finish_connect`
(WhatsApp through `connect_with_keys`). What a platform asks for is its
`ConnectForm`. The page already drew that and names no platform.

A browser sign-in is stored as a hash of the platform's state, with the member
and the session, in `conv_connect_attempts`. It is used once and it expires.
Another member or another session does not spend it, and nothing is connected.
The operator's command does not pass a session, so it is unchanged.

A token typed on the page is handed to the platform adapter, which puts it in
the vault. The answer and the log do not contain it.


## Holds

- X still has its own routes. `api/connect.py` keeps the one branch those routes
  already required, so a key is not taken for X on the generic path. Instagram,
  Messenger and WhatsApp are not named there.
- The sign-in binding is the web service's. A caller of the adapter's
  `finish_connect` directly, as the operator command does, does not pass a session.

## Open

- **The first organisation is made with the `first-org` operator command, which exists
  and is documented in `docs/11-first-start.md`.** What is deferred is only an in-browser
  page for it. A page was built and taken out: the web service signs in to the database
  with the narrow role and is not given the owner's password (Compose, Helm), and row
  security hid the existing organisation from an owner that is no superuser, so the page
  never closed. A safe page needs a small service of its own that holds the owner's
  password, runs after the migration and ends when the organisation exists.
- Rows of `conv_connect_attempts` that expired are never deleted (low: a hash and ids).
- Nothing here was run against Meta or X. The tests use each platform's stand-in.
- The full suite was not run.
