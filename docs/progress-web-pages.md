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

## Open

- The route `GET /v1/inbox` must read `private=true|false` into
  `InboxFilter.private`; 37c6dd31 ignores it, so that filter does nothing there.
  It returns `InboxRow` whole, so the rest needs no change.
- No route marks a private conversation read, so no unread mark is shown.
- A private conversation's rows name no person: `GET /v1/dm-conversations` gives
  none.
- Private conversations have no page entry in `ui/pages.py`; they are a view of
  the inbox with no address of their own.
- No screen asks for approval of a draft: `POST /v1/drafts/{id}/submit` has no
  handler.
- Why a policy asked for a person: the request still holds one fixed sentence.
- No QR code for the authenticator.
- Composition does not yet serve `Application` (docs/progress-web-api.md).
