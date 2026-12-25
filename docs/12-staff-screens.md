# The staff screens

KazSocial serves its own screens: one program to install. They are plain HTML,
CSS and JavaScript modules over the `/v1` API, with no framework, no build step
and nothing from an outside server. The look is in
[04-decisions.md](04-decisions.md), section 3.

| Where | What |
|---|---|
| `src/kazsocial/api/web.py` | Serves the files: GET only, a list made at start, its own policy |
| `src/kazsocial/ui/web/app.js` | The frame: menu, top bar, stop button, language, theme, session |
| `src/kazsocial/ui/web/routes.js` | Every screen's address |
| `src/kazsocial/ui/web/api.js` | The only way to call `/v1` |
| `src/kazsocial/ui/web/parts.js` | The parts every screen uses |
| `src/kazsocial/ui/web/lang` | `en.json` and `ar.json`, the same keys |
| `src/kazsocial/ui/web/app.css` | The one style sheet, for both themes and both directions |
| `src/kazsocial/ui/pages.py` | The catalogue: each screen's path, permission and title |

## Add a screen

1. Write `src/kazsocial/ui/web/pages/<name>.js`. Export a function that takes
   the address's `params` and returns the element to show. It begins with
   `heading(t("page.<name>"))`.
2. Add it to `routes.js`: `path`, `page` (its name in `Pages`), `title`,
   `access` (`public`, `signed_in` or `member`) and `render`. The path is the
   one `pages.py` gives, with `{id}` for an item.
3. A menu entry also has `menu: true` and `probe`: the first reading the screen
   makes. The entry is shown only when that reading answers, so a person who may
   not open it, and a route not built yet, leave it out.
4. Add the path to `PAGE_PATHS` in `api/web.py`, or to `_ITEM` for an item.
5. Put every string in both `lang` files. A set of screens keeps its strings,
   routes and addresses in a block of its own, so that two branches join.
6. When the screen works against built routes, set `status=W` on its
   `ui.page.<name>` option and run `scripts/gen_catalog.py --write`.

## The parts

| Part | Use |
|---|---|
| `card`, `heading`, `button` | The shape of a screen |
| `loaded(read, draw)` | Read, with the loading, error and ready states |
| `empty`, `failed`, `loading` | The same states, by hand |
| `table({columns, load, emptyText, caption})` | A list read a page at a time |
| `form({fields, submit, label})` | Labelled fields; what `submit` throws is shown |
| `dialog({title, body, fields, label, danger, submit})` | Ask before doing |
| `badge`, `date`, `notice` | A state, a time, a short message |
| `said(text)`, `name(text)` | Words that came from outside |
| `secret(lines)` | Something shown once |

## Rules

- **Text is never HTML.** Build elements with `h()` in `dom.js`. No script sets
  `innerHTML` or anything like it, and a test looks for it.
- **A person's words are marked** with `said()`, and run in their own direction.
  An address from outside is shown as text. It is never a link: `h()` refuses
  any link that does not lead to this site.
- **Nothing is sent again by itself.** `request()` never retries. When the
  outcome of a change is not known, it says so: check before you try again.
- **`If-Match`** carries the `etag` of the reading the person saw. A 412 means
  it changed: read again, show the new one, and let them decide.
- **No secret in an address or in the browser's storage.** Stored: the language,
  the theme and the ids of the organisations to choose from. A token in a mailed
  link is read once and removed from the address bar.
- **Both languages and both themes are equal.** Use logical CSS properties
  (`margin-inline-start`, not `margin-left`) and the colour tokens at the top of
  `app.css`. Look at each screen in English and Arabic, light and dark, wide and
  on a phone.
- **No inline script or style.** The policy the files are served with refuses
  them.
