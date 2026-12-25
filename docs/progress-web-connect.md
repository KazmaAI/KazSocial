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

The first organisation is made at `/sign-up`, once. The web service prints a
code when it starts and no organisation exists. The code is a hash in
`setup_codes`, works for one hour, and a restart replaces it. Two creates at
once take one lock; the second is refused. `first-org` uses the same lock.
The guide, in both languages, says the page first and the command second.

## Holds

- X still has its own routes. `api/connect.py` keeps the one branch those routes
  already required, so a key is not taken for X on the generic path. Instagram,
  Messenger and WhatsApp are not named there.
- The profile is applied after the organisation row is stored. A failure there
  leaves the organisation, and the page is closed.
- The sign-in binding is the web service's. A caller of the adapter's
  `finish_connect` directly, as the operator command does, does not pass a session.

## Open

- Nothing here was run against Meta or X. The tests use each platform's stand-in.
- The full suite was not run.
