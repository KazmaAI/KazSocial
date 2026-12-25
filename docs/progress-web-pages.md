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

## Open

- No route gives the names of a person's organisations: the choosing screen
  shows each by its place in the list and the end of its id. The list comes from
  the sign-in answer and lasts as long as the tab.
- No route says what a member may do, so a menu entry asks its own first
  reading.
- Composition does not yet serve `Application` (docs/progress-web-api.md).
