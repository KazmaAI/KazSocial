"""The visible text of an HTML page, read with the standard library.

Scripts, styles, forms' hidden parts and elements marked hidden are dropped,
and no attribute, link or address is kept or followed.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

from kazsocial.kernel.errors import RefusedBeforeEffect

_DROPPED = frozenset({"script", "style", "noscript", "template", "svg", "iframe", "object", "select", "head"})
_VOID = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr",
})
_BLOCK = frozenset({
    "address", "article", "aside", "blockquote", "br", "caption", "dd", "div", "dl", "dt", "figure",
    "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p", "pre",
    "section", "table", "tr", "ul",
})
#: Elements a new one of the same kind closes without an end tag.
_IMPLIED = frozenset({"p", "li", "tr", "td", "th", "option", "dt", "dd"})
_HIDING = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.IGNORECASE)
_MOST_OPEN = 512


class _Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.open: list[tuple[str, bool]] = []
        self.hidden = 0
        self.text: list[str] = []
        self.title: list[str] = []
        self.language: str | None = None

    def handle_starttag(self, tag, attrs) -> None:
        given = dict(attrs)
        if tag == "html":
            self.language = (given.get("lang") or "").split("-")[0].lower() or None
        if tag in _BLOCK:
            self.text.append("\n")
        if tag in _VOID:
            return
        if tag == "body":
            # A head left open ends where the body starts.
            self.open, self.hidden = [], 0
        if tag in _IMPLIED and self.open and self.open[-1][0] == tag:
            self._pop()
        hides = (tag in _DROPPED or "hidden" in given or given.get("aria-hidden") == "true"
                 or bool(_HIDING.search(given.get("style") or "")))
        if len(self.open) >= _MOST_OPEN:
            raise RefusedBeforeEffect(
                "The page is nested too deeply. الصفحة متداخلة أكثر من المسموح.",
                reason="unreadable_document")
        self.open.append((tag, hides))
        self.hidden += hides
        if tag in ("td", "th"):
            self.text.append(" ")

    def handle_startendtag(self, tag, attrs) -> None:
        if tag in _BLOCK:
            self.text.append("\n")

    def handle_endtag(self, tag) -> None:
        if any(held == tag for held, _ in self.open):
            while self._pop() != tag:
                pass
        if tag in _BLOCK:
            self.text.append("\n")

    def _pop(self) -> str:
        tag, hides = self.open.pop()
        self.hidden -= hides
        return tag

    def handle_data(self, data) -> None:
        # The title sits in the head, which is otherwise dropped.
        if self.open and self.open[-1][0] == "title":
            self.title.append(data)
        elif not self.hidden:
            self.text.append(data)


def page_text(html: str) -> tuple[str, str, str | None]:
    """The title, the visible text and the declared language of *html*."""
    page = _Page()
    page.feed(html)
    page.close()
    text = re.sub(r"[^\S\n]+", " ", "".join(page.text))
    text = re.sub(r"\s*\n\s*", "\n\n", text).strip()
    return " ".join("".join(page.title).split()), text, page.language
