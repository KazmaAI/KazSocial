"""The staff screens: their files, how they are served, and what they must never do.

No browser and no socket: the files are read, and the application is called directly.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from kazsocial.api import web
from kazsocial.api.http import Application
from kazsocial.ui.accessibility import contrast_ratio
from test_start import run

WEB = Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "ui" / "web"
SCRIPTS = sorted(WEB.rglob("*.js"))
CSS = (WEB / "app.css").read_text(encoding="utf-8")
INDEX = (WEB / "index.html").read_text(encoding="utf-8")


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def words(language: str) -> dict[str, str]:
    return json.loads(text(WEB / "lang" / f"{language}.json"))


def get(path: str, method: str = "GET", headers: tuple = ()) -> tuple[int, dict, bytes]:
    sent: list[dict] = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    app = Application(SimpleNamespace(trusted_proxies=frozenset(), limiter=Open()), {})
    scope = {"type": "http", "method": method, "path": path, "query_string": b"",
             "headers": [(k.encode(), v.encode()) for k, v in headers], "client": ("192.0.2.1", 1)}
    run(app(scope, receive, send))
    found = {k.decode(): v.decode() for k, v in sent[0]["headers"]}
    return sent[0]["status"], found, sent[1]["body"]


class Open:
    async def hit_anonymous(self, rule, key):
        return SimpleNamespace(allowed=True, limit=rule.limit, remaining=1, retry_after_s=0)


# --- two languages ------------------------------------------------------------


def test_both_languages_have_the_same_strings() -> None:
    english, arabic = words("en"), words("ar")
    assert sorted(english) == sorted(arabic)
    for key, value in english.items():
        assert value.strip() and arabic[key].strip(), key
        assert set(re.findall(r"\{\w+\}", value)) == set(re.findall(r"\{\w+\}", arabic[key])), key
        if key != "app.name":
            assert key == "language.other" or re.search("[\u0600-\u06ff]", arabic[key]), key


def test_every_string_a_script_names_exists() -> None:
    named = set()
    for path in SCRIPTS:
        source = text(path)
        named |= set(re.findall(r"""\bt\(\s*["']([a-z0-9_.]+)["']""", source))
        named |= set(re.findall(r"""\b(?:title|label|hint|key):\s*["']([a-z_]+\.[a-z0-9_.]+)["']""",
                                source))
    assert named
    assert sorted(named - set(words("en"))) == []


# --- what is never done -------------------------------------------------------

_AS_HTML = re.compile(
    r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|DOMParser|createContextualFragment"
    r"|srcdoc|\beval\(|new Function|setHTML")


def test_nothing_from_outside_is_put_in_as_html() -> None:
    assert SCRIPTS
    for path in SCRIPTS:
        assert _AS_HTML.search(text(path)) is None, path.name


def test_the_page_has_no_inline_script_or_style() -> None:
    for tag in re.findall(r"<script[^>]*>", INDEX):
        assert " src=" in tag, tag
    assert "<style" not in INDEX and re.search(r"\sstyle=|\son[a-z]+=", INDEX) is None
    for path in SCRIPTS:
        assert re.search(r"""setAttribute\(\s*["']style|\bstyle:\s""", text(path)) is None, path.name


def test_nothing_comes_from_another_server() -> None:
    for path in [*SCRIPTS, *WEB.rglob("*.css"), *WEB.rglob("*.html"), *WEB.rglob("*.svg")]:
        found = re.findall(r"""https?://[^\s"')]+""", text(path))
        assert [url for url in found if url != "http://www.w3.org/2000/svg"] == [], path.name


def test_only_choices_are_stored_in_the_browser() -> None:
    """The language, the theme and the organisations to choose from: never a secret."""
    for path in SCRIPTS:
        source = text(path)
        assert "document.cookie" not in source and "indexedDB" not in source, path.name
        for name in re.findall(r"setItem\(\s*([^,]+),", source):
            assert name in ("LANG_KEY", "THEME_KEY", "ORGANISATIONS_KEY"), (path.name, name)


def test_only_the_request_helper_and_the_words_call_the_server() -> None:
    assert sorted(p.name for p in SCRIPTS if re.search(r"\bfetch\(", text(p))) == ["api.js", "i18n.js"]
    for path in SCRIPTS:
        assert re.search(r"XMLHttpRequest|sendBeacon|WebSocket|EventSource", text(path)) is None


def test_a_link_can_only_lead_to_this_site() -> None:
    assert "SAFE_LINK" in text(WEB / "dom.js")
    for path in SCRIPTS:
        assert re.search(r"\.href\s*=|window\.open\(|location\.(?:assign|replace)\(", text(path)) is None


# --- the look ------------------------------------------------------------------


def test_the_layout_turns_around_with_no_second_style_sheet() -> None:
    one_side = re.compile(
        r"(?:margin|padding|border)-(?:left|right)\b|(?<![-\w])(?:left|right)\s*:"
        r"|(?:float|text-align)\s*:\s*(?:left|right)")
    assert one_side.findall(CSS) == []
    assert [p.name for p in WEB.rglob("*.css")] == ["app.css"]


def theme(selector: str) -> dict[str, str]:
    block = re.search(re.escape(selector) + r"\s*\{(.*?)\}", CSS, re.DOTALL).group(1)
    return dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-f]{6})\b", block))


@pytest.mark.parametrize("selector", [":root", ':root[data-theme="dark"]'])
def test_both_themes_meet_contrast_aa(selector: str) -> None:
    found = theme(selector)
    for surface in ("page", "card", "inset"):
        for ink in ("text", "muted", "link", "danger", "good", "warning"):
            assert contrast_ratio(found[ink], found[surface]) >= 4.5, (selector, ink, surface)
    assert contrast_ratio(found["on-accent"], found["accent"]) >= 4.5
    assert contrast_ratio(found["on-danger"], found["danger"]) >= 4.5


def test_the_house_colours_are_the_decided_ones() -> None:
    decided = {
        ':root[data-theme="dark"]': ("#080d18", "#101a2e", "#060a14", "#1e2d4a", "#eef3fb", "#3b82f6"),
        ":root": ("#f4f7fd", "#ffffff", "#ecf1f9", "#dde5f0", "#0c1526", "#2563eb"),
    }
    for selector, values in decided.items():
        found = theme(selector)
        assert tuple(found[n] for n in ("page", "card", "inset", "line", "text", "accent")) == values


def test_motion_can_be_turned_off() -> None:
    assert "prefers-reduced-motion" in CSS


def test_the_fonts_and_their_licence_ship() -> None:
    named = re.findall(r'url\("fonts/([^"]+)"\)', CSS)
    assert named and all(name.endswith(".woff2") and (WEB / "fonts" / name).is_file() for name in named)
    assert sorted(named) == sorted(p.name for p in (WEB / "fonts").glob("*.woff2"))
    assert "SIL Open Font License" in text(WEB / "fonts" / "OFL-IBM-Plex.txt")


# --- serving --------------------------------------------------------------------


def test_the_application_serves_the_files_with_their_own_policy() -> None:
    status, headers, body = get("/")
    assert status == 200 and body == (WEB / "index.html").read_bytes()
    assert headers["content-type"] == "text/html; charset=utf-8"
    policy = dict(part.strip().split(" ", 1) for part in headers["content-security-policy"].split(";"))
    assert policy["default-src"] == "'none'" and policy["frame-ancestors"] == "'none'"
    for name in ("script-src", "style-src", "font-src", "img-src", "connect-src"):
        assert policy[name] == "'self'", name
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert get("/app/app.js")[1]["content-type"] == "text/javascript; charset=utf-8"
    assert get("/app/app.css")[1]["content-type"] == "text/css; charset=utf-8"
    font = next((WEB / "fonts").glob("*.woff2")).name
    assert get(f"/app/fonts/{font}")[1]["content-type"] == "font/woff2"


def test_an_unchanged_file_is_not_sent_again() -> None:
    _, headers, _ = get("/app/app.js")
    status, _, body = get("/app/app.js", headers=(("if-none-match", headers["etag"]),))
    assert (status, body) == (304, b"")


def test_only_listed_files_are_served_and_only_to_get() -> None:
    assert get("/", "POST")[0] == 405
    for path in ("/app/../http.py", "/app/..%2fhttp.py", "/app/nothing.js", "/app/", "/nothing"):
        assert get(path)[0] == 404, path
    assert get("/v1/nothing")[1]["content-type"] == "application/problem+json"


def test_the_links_in_the_mails_open_pages() -> None:
    from kazsocial.modules.identity.adapters.mail_smtp import SmtpMail

    mail = SmtpMail({"link_base": "https://social.example.test"})
    source = text(Path(__file__).resolve().parents[1] / "src" / "kazsocial" / "modules"
                  / "identity" / "adapters" / "mail_smtp.py")
    pages = re.findall(r'self\._link\("([a-z-]+)"', source)
    assert sorted(pages) == ["accept-invitation", "reset-password"]
    for page in pages:
        path = mail._link(page, "made-up").removeprefix("https://social.example.test").split("#")[0]
        assert get(path)[0] == 200, path
        assert f'"{path}"' in text(WEB / "routes.js"), path


def test_every_page_the_scripts_route_is_served() -> None:
    paths = re.findall(r"""\bpath:\s*"(/[^"]*)\"""", text(WEB / "routes.js"))
    assert paths
    for path in paths:
        status, headers, _ = get(path.replace("{id}", str(uuid4())))
        assert status == 200 and headers["content-type"].startswith("text/html"), path
    assert set(web.PAGE_PATHS) == {p for p in paths if "{id}" not in p}


def test_the_catalogue_names_the_address_each_screen_has() -> None:
    from kazsocial.ui.pages import Pages

    for path, ident in re.findall(r"""\bpath:\s*"([^"]+)",\s*page:\s*"(\w+)\"""", text(WEB / "routes.js")):
        assert re.sub(r"\{\w+\}", "{id}", getattr(Pages, ident).path) == path, ident


# --- the calls the screens make -----------------------------------------------

_CALL = re.compile(r"""request\(\s*"(GET|POST|PUT|PATCH|DELETE)",\s*[`"](/v1/[^`"?]*)""")


def calls() -> list[tuple[str, str, str]]:
    return [(path.name, method, address)
            for path in SCRIPTS for method, address in _CALL.findall(text(path))]


def test_every_call_names_a_route_of_the_api() -> None:
    from kazsocial.api.routes import ROUTES

    patterns = [(r.method.value, re.compile(re.sub(r"\{\w+\}", "[^/]+", r.path) + r"\Z"))
                for r in ROUTES]
    found = calls()
    assert len(found) >= 25
    for name, method, address in found:
        sample = re.sub(r"\$\{[^}]+\}", "x", address)
        assert any(m == method and p.match(sample) for m, p in patterns), (name, method, address)
    for address in re.findall(r"""\bprobe:\s*"(/v1/[^"?]*)""", text(WEB / "routes.js")):
        assert any(m == "GET" and p.match(address) for m, p in patterns), address


def test_a_decision_carries_the_version_that_was_on_the_screen() -> None:
    source = text(WEB / "pages" / "approvals.js")
    decisions = re.findall(r"""request\(\s*"(?:POST|PATCH)",[^;]*?\);""", source, re.DOTALL)
    # Three decisions carry the version on the screen. Saving an approved
    # answer from a correction creates a new row, so it has no version to send.
    assert len(decisions) == 4
    kept = [call for call in decisions if "from-correction" in call]
    versioned = [call for call in decisions if call not in kept]
    assert len(kept) == 1 and "ifMatch" not in kept[0]
    assert len(versioned) == 3
    for call in versioned:
        assert "ifMatch" in call, call


def test_words_from_outside_are_marked_as_a_persons() -> None:
    for name in ("approvals.js",):
        assert "said(" in text(WEB / "pages" / name), name


def test_what_is_shown_once_goes_through_the_one_part_for_it() -> None:
    account = text(WEB / "pages" / "account.js")
    for address in ("/v1/me/recovery-codes", "/v1/me/channel-links/code", "/v1/me/totp"):
        assert address in account, address
    assert account.count("secret(") >= 3


def test_an_unknown_outcome_is_said_and_not_repeated() -> None:
    source = text(WEB / "api.js")
    # request() and download() each send once, with their own fetch. Neither retries.
    assert source.count("fetch(") == 2 and "async function download" in source
    assert "error.unknown_outcome" in source
    assert re.search(r"\bfor\s*\(|\bwhile\s*\(|setTimeout|retry", source) is None


# --- the desk, the figures and home --------------------------------------------


def test_one_press_sends_one_answer_and_an_unknown_one_says_to_look_first() -> None:
    desk = text(WEB / "pages" / "desk.js")
    assert desk.count("/reply-now") == 1
    assert "failure.unknown" in desk and '"answer.unknown"' in desk
    for lang, word in (("en", "platform"), ("ar", "المنصة")):
        assert word in words(lang)["answer.unknown"]


def test_no_answer_box_while_one_is_on_its_way() -> None:
    inbox = text(WEB / "pages" / "inbox.js")
    assert '"outcome_unknown"' in inbox and "blocked ? null" in inbox


def test_a_private_row_shows_no_words() -> None:
    inbox = text(WEB / "pages" / "inbox.js")
    assert 'if (item.private) return h("p", { class: "muted" }, t("inbox.private_message"));' in inbox


def test_a_cost_that_is_not_known_is_said_so() -> None:
    numbers = text(WEB / "pages" / "numbers.js")
    assert '"numbers.cost_unknown"' in numbers and '"numbers.unknown"' in numbers
    assert "cost_unknown_calls" in numbers


def test_home_draws_no_card_with_nothing_in_it() -> None:
    assert "(lines.length\n  ? card(" in text(WEB / "pages" / "home.js")


def test_the_authenticator_picture_is_drawn_in_the_page_and_sends_nothing() -> None:
    code = (WEB / "qr.js").read_text(encoding="utf-8")
    for forbidden in ("import ", "fetch(", "XMLHttpRequest", "Image(", "src=", "href",
                      "localStorage", "sessionStorage", "console."):
        assert forbidden not in code, forbidden
    account = (WEB / "pages" / "account.js").read_text(encoding="utf-8")
    assert 'qr(uri, t("account.qr_label"))' in account


def test_a_firing_alert_carries_its_own_title_in_both_languages() -> None:
    from kazsocial.modules.observability.adapters.alerts import _titled
    from kazsocial.modules.observability.ports import ALERT_CATALOGUE

    row = {"alert_id": "database.unreachable", "fingerprint": "", "fired_at": None,
           "resolved_at": None, "acknowledged_by": None, "details": {}}
    assert _titled(row).title == ALERT_CATALOGUE["database.unreachable"].title
    assert _titled({**row, "alert_id": "made.up"}).title is None
    screen = (WEB / "pages" / "operations.js").read_text(encoding="utf-8")
    assert "one.title[language()]" in screen


def test_drawing_again_does_not_lose_the_keyboard_s_place() -> None:
    assert "box.focus()" in (WEB / "parts.js").read_text(encoding="utf-8")


def test_every_screen_and_every_menu_entry_is_a_wired_page() -> None:
    from kazsocial.options.model import Status
    from kazsocial.options.registry import by_id

    options = by_id()
    for page in re.findall(r'page: "([a-z_]+)"', (WEB / "routes.js").read_text(encoding="utf-8")):
        assert options[f"ui.page.{page}"].status is Status.WIRED, page


def test_a_correction_and_a_special_day_have_routes_of_their_own() -> None:
    from kazsocial.api.handlers import HANDLERS
    from kazsocial.api.routes import ROUTES

    for method, path in (
        ("POST", "/v1/knowledge/approved-answers/from-correction"), ("GET", "/v1/occasions"),
        ("GET", "/v1/occasions/{id}"), ("POST", "/v1/occasions"), ("PATCH", "/v1/occasions/{id}"),
        ("DELETE", "/v1/occasions/{id}"),
    ):
        assert (method, path) in HANDLERS
        assert any(r.method == method and r.path == path for r in ROUTES), path
    # A change or a removal names the state that was read.
    assert HANDLERS[("PATCH", "/v1/occasions/{id}")].version is not None
    assert HANDLERS[("DELETE", "/v1/occasions/{id}")].version is not None


def test_a_change_made_elsewhere_reads_again() -> None:
    more = (WEB / "pages" / "more.js").read_text(encoding="utf-8")
    # Changed elsewhere, by status or by code: nothing was saved, so it is read again.
    assert "failure.status !== 412" in more and 'failure.code !== "version"' in more
    assert "done();" in more


def test_the_web_risk_key_is_typed_hidden_and_never_shown() -> None:
    rules = (WEB / "pages" / "rules.js").read_text(encoding="utf-8")
    assert "/v1/moderation/web-risk" in rules and 'type: "password"' in rules
    assert "data.key}" not in rules and "data.key)" not in rules


def test_trying_the_agent_sends_nothing_and_waits_for_its_service() -> None:
    from kazsocial.api.handlers import HANDLERS
    from kazsocial.api.routes import ROUTES

    assert ("POST", "/v1/agent/try") in HANDLERS
    assert any(r.path == "/v1/agent/try" and r.permission == "moderation.view" for r in ROUTES)


def test_the_screens_ask_which_buttons_this_member_may_press() -> None:
    from kazsocial.api.additions import BUTTON_RIGHTS
    from kazsocial.api.routes import ROUTES

    named = {r.permission for r in ROUTES}
    assert set(BUTTON_RIGHTS) <= named
    used = set()
    for script in SCRIPTS:
        used |= set(re.findall(r'may\("([a-z_.]+)"\)', script.read_text(encoding="utf-8")))
    assert used and used <= set(BUTTON_RIGHTS)


def test_the_menu_asks_whether_a_screen_opens_and_every_member_route_names_a_right() -> None:
    from kazsocial.api.contract import RouteAuth
    from kazsocial.api.routes import ROUTES

    assert "entries.map(mayOpen)" in (WEB / "app.js").read_text(encoding="utf-8")
    assert not [r.path for r in ROUTES if r.auth is RouteAuth.MEMBER and r.permission is None]
