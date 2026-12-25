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
- Wired: the four account pages.

## Built: the desk, the figures and a new home

- Inbox rows: network, who wrote, first words or "private message", age, who has
  it, labels, state. Filters: state, mine, account, label, private or public,
  workspace when there is more than one. `InboxService.items` now returns
  `InboxRow` in one read; `InboxFilter.private` is new.
- One exchange: oldest first, each side told by place, edge and a word. Take,
  give back, give to a colleague, put off, label, escalate, done, set aside,
  open again, save a draft, answer. No answer box while one is waiting or its
  outcome is unknown.
- Private conversations (a second view of the inbox), drafts and one draft.
- Numbers and costs, health, alerts. Bars are `progress` elements. A cost that is
  not known is said to be unknown.
- Home: what waits first; a card with nothing to say is not drawn.
- My name and language, removing the authenticator, organisations by name.
- Wired: dashboard, approvals, approval, stop-all.

## Holds

- A menu entry shows only when its screen's first reading answers.
- The desk, numbers, health, alerts and `me/organisations` screens were written
  against commit 37c6dd31 of branch staff-accounts, which was not yet in round9.
  When it is joined, wire `ui.page.inbox`, `conversation`, `drafts`, `draft`,
  `analytics`, `health` and `alerts`.
- `ui/web/lang/*.json` names each alert: a new alert needs its two lines there,
  or the screen shows its id.
- `tests/test_staff_screens.py` has five new tests, written after the scripts.

## Built: the last five points

- A draft has "Ask for approval", with done, refused and unknown answers.
- The private list names the person and shows what is not read. Opening a
  conversation's newest messages marks it read (`api/desk.py`, on the events GET,
  because no route is declared for marking).
- The approvals service gives the governor's recorded reason (`ApprovalView.why`)
  and the approval screen shows it, in both languages.
- The authenticator's QR code is drawn by `ui/web/qr.js`. Its squares were
  compared with the Python `qrcode` library for 20 lengths, versions 1 to 15:
  all the same. It has not been scanned with a phone.
- A new alert shows the server's title. Drawing again keeps the keyboard's place.
- Looked at with made-up data: the colleague, label, escalate and snooze dialogs
  (focus goes in, is labelled, returns), and a name on every control.

## Built: pages wired, corrections, special days

- Wired: ui.page.inbox, conversation, drafts, draft, analytics, health, alerts
  and approved_answers. A test holds that every screen is a wired page. All
  other pages stay stubs and have no screen, so no menu entry.
- "Keep as an approved answer" on an approved request whose words a person
  wrote; `/knowledge/approved-answers` approves and withdraws.
- Special days are written, changed and removed on the voice screen.
- New handlers are in `api/additions.py`, declared in `api/routes.py`.
- An edit refused because the record changed elsewhere closes and shows it anew.
- Keyboard: every signed-in screen was swept in English for unnamed or
  unfocusable controls (none) and in Arabic for unnamed ones (none), with made-up
  or empty data. Real keys were pressed only on the approved answers page.

## Built: rights on buttons, the try, the Web Risk card

- `GET /v1/me/rights` names which of the screens' rights a member holds, for the
  organisation or in any workspace. `ui/web/rights.js` hides buttons with it;
  when it cannot be read, all are shown. The server still checks every change.
- The first-use try shows the agent's whole answer through `POST /v1/agent/try`.
- The rules screen has a Web Risk key card for staff-accounts' route.
- Walked as administrator, reviewer and drafter with made-up data and the
  built-in roles' rights. Public sign-in screens: every control has a name and
  takes focus.

## Open

- `api/handlers.py` `Deps` needs `trying: object = None`, and the composition
  `"trying": TryAnswer(runtime.drafting.agent)`. Until then the try shows the
  checks only.
- The Web Risk card stays hidden until staff-accounts' route is joined, and the
  test that every call names a route fails until then.
- Arabic was not reviewed line by line, nor every page's words for jargon.
- Removing a behaviour record or a word list sends no version.
- A request has a reason only where the governor recorded a decision.
- No screen reader program was run. The QR code was not scanned with a phone.
- Composition does not yet serve `Application` (docs/progress-web-api.md).
