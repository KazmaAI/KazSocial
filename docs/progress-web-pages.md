# The staff screens (branch web-pages)

Not run: tests are forbidden on this PC. `tests/test_staff_screens.py` collects
only. The screens were looked at in a browser, served on 127.0.0.1 with made-up
data by a script outside the repository.

## Built: the frame, the parts and signing in

- `api/web.py`: the files, outside `/v1`, hooked into `Application` in one line.
- The frame, the request helper, the parts, two languages, both themes.
- Sign-in, second step, forgot, reset, accept an invitation, choose the
  organisation. Paths in `pages.py` now match the mailed links
  (`/reset-password`, `/accept-invitation`).
- Fonts: IBM Plex Sans Arabic 400, 500, 600 and IBM Plex Mono 400, with the
  licence.
- Options wired: six sign-in pages, dark mode, right-to-left, language switch,
  phones. How to add a screen: [12-staff-screens.md](12-staff-screens.md).

## Built: home, approvals, inbox, stop all, my account

- Home, each part read on its own: what waits, what is stopped, unread
  notices, what is not set up. A part the person may not see is left out.
- Approvals list and one request: the words, the message being answered and the
  agent's note where a route gives them, why it needs a person, edit, approve,
  reject with a reason. Each decision sends `If-Match` with the version on the
  screen. After a 409, a 412 or an unknown outcome the request is read again.
- Stop all: what is stopped, stop, let go again, each with a reason.
- My account: profile (to read), password, authenticator app and recovery
  codes, sessions, chat app links, notices.
- Wired: the four account pages. Not wired: the dashboard, approvals, approval,
  stop-all, inbox and conversation pages, whose readings are not built here.

## Holds

- A menu entry shows only when its screen's first reading answers.
- Approvals, stop-all list and edit were written against branch staff-accounts
  (`git show staff-accounts:src/kazsocial/api/handlers.py`), not run with it.
  When it is joined, wire `ui.page.dashboard`, `ui.page.approvals`,
  `ui.page.approval` and `ui.page.stop_all`.
- `http.py` here compares `If-Match` on `PUT`, `PATCH` and `DELETE` only;
  staff-accounts changes that to every method but `GET`, which approve and
  reject need.

## Open: routes these screens lack

- `GET /v1/inbox`, `GET /v1/inbox/{id}`: answer 501. The inbox entry is hidden
  and both pages say "not available yet".
- No route gives the messages of a conversation, of any network.
- `GET /v1/mentions/{id}`: 501, so an approval cannot show what is answered.
- No route gives why a policy asked for a person: the request holds one fixed
  English sentence, which the screen translates.
- `GET /v1/me/organisations`: 501 and only for a member, so choosing an
  organisation shows the end of its id.
- `GET /v1/me/permissions`: 501, so each menu entry asks its own reading.
- `PATCH /v1/me`, `DELETE /v1/me/totp`: 501. Name, email and removing the
  authenticator are not offered.
- Nothing says whether a person has the second step on, so home cannot ask them
  to set it up, and the security page offers both actions.
- Connecting an X account and a chat app have no screen here (branch
  moderation-core builds them); home says so without a link.
- No QR code for the authenticator: the key is typed or the address copied.
- Composition does not yet serve `Application` (docs/progress-web-api.md).
