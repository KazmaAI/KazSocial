"""Link safety checks.

``BuiltInLinks`` judges an address by the organisation's own allowed and blocked
sites and by what the address itself shows. Nothing is fetched. Google Web Risk
is asked only when the organisation turns it on. A class that is a stub raises
``NotWired`` with its option id.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import re
import unicodedata
from typing import Final
from urllib.parse import unquote, urlencode, urlsplit

from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import ConfigError
from kazsocial.kernel.base import Adapter
from kazsocial.modules.moderation.ports import LinkSafetyPort, LinkVerdict, ModerationAction
from kazsocial.modules.security.ports import OutboundRequest, SecretRef, SecretRefId

_log = logging.getLogger(__name__)

_MOST_URL: Final = 2048
#: Services whose address hides where it leads.
_SHORT_LINKS: Final = frozenset({
    "bit.ly", "j.mp", "tinyurl.com", "goo.gl", "ow.ly", "buff.ly", "is.gd", "v.gd",
    "cutt.ly", "rb.gy", "rebrand.ly", "shorturl.at", "t.ly", "tiny.cc", "s.id", "bl.ink",
    "lnkd.in", "dlvr.it", "ift.tt", "trib.al", "qr.ae", "soo.gd", "clck.ru", "shorte.st",
    "adf.ly", "wa.link", "fb.me", "youtu.be",
})
_DECLARED_HOSTS: frozenset[str] | None = None
#: A last label like this is read by a browser as part of an IP address.
_NUMBER = re.compile(r"0x[0-9a-f]*|[0-9]+")
_WEB_RISK_URL: Final = "https://webrisk.googleapis.com/v1/uris:search"
_WEB_RISK_TYPES: Final = ("MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE")


def _short_hosts() -> frozenset[str]:
    """Shared shorteners, plus the hosts each network module declares."""
    global _DECLARED_HOSTS
    if _DECLARED_HOSTS is not None:
        return _DECLARED_HOSTS
    hosts = set(_SHORT_LINKS)
    import importlib

    from kazsocial.kernel.loader import find_builtin

    for module in find_builtin():
        try:
            kinds = importlib.import_module(f"{module.package}.kinds")
        except ImportError:
            continue
        declared = getattr(kinds, "LINK_HOSTS", ())
        if isinstance(declared, tuple):
            hosts.update(declared)
    _DECLARED_HOSTS = frozenset(hosts)
    return _DECLARED_HOSTS


def _script(char: str) -> str:
    name = unicodedata.name(char, "")
    return name.split(" ", 1)[0]


def _lookalike(host: str) -> bool:
    """Letters that could pass for others: two alphabets in one name, or marked Latin."""
    scripts: set[str] = set()
    for label in host.split("."):
        if label.startswith("xn--"):
            try:
                label = label.encode("ascii").decode("idna")
            except UnicodeError:
                return True
        for char in label:
            if not char.isalpha():
                continue
            script = _script(char)
            if script == "LATIN" and not char.isascii():
                return True
            scripts.add(script)
    return len(scripts) > 1


def _host(url: str):
    """The split address and its host, or None for one that cannot be read."""
    try:
        parts = urlsplit(url if "://" in url else f"//{url}")
        host = (parts.hostname or "").rstrip(".")
    except ValueError:
        return None, ""
    return parts, host


def _numeric(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return _NUMBER.fullmatch(host.rsplit(".", 1)[-1]) is not None
    return True


def address_signals(url: str) -> tuple[str, ...]:
    """What the address itself shows against it. Empty: nothing."""
    found: list[str] = []
    if any(unicodedata.category(char) in ("Cf", "Cc") or char.isspace() for char in url):
        found.append("hidden_characters")
    # One address written inside another: what is shown is not where it leads.
    wrapped = "\\" in url or "](" in url
    parts, host = _host(url)
    if parts is None or not host or len(url) > _MOST_URL:
        return (*found, *(("hidden_target",) if wrapped else ()), "unreadable")
    if parts.scheme != "https":
        found.append("not_https")
    if "@" in parts.netloc:
        found.append("user_name")
    if _numeric(host):
        found.append("ip_address")
    elif _lookalike(host):
        found.append("lookalike_letters")
    short = _short_hosts()
    if host in short or host.removeprefix("www.") in short:
        found.append("short_link")
    rest = unquote(f"{parts.path}?{parts.query}#{parts.fragment}").casefold()
    if wrapped or "%" in parts.netloc or "://" in rest or "=//" in rest or "=www." in rest:
        found.append("hidden_target")
    return tuple(found)


class BuiltInLinks(Adapter, LinkSafetyPort):
    """The organisation's sites and the address itself.

    ``config`` holds ``store`` (the moderation store, for the domain lists),
    ``documents`` (:class:`LinkDocuments`, optional) and ``outside`` (a
    :class:`GoogleWebRiskLinks`, optional). A domains list that allows names
    the sites that pass; one that blocks or ignores refuses; one that asks for
    review asks. Anything else is unknown. A read that fails raises, so a
    person is asked.
    """

    option_id = "moderation.links.builtin"

    async def check_links(
        self, ctx: Context, urls: tuple[str, ...], *, by_agent: bool = True,
    ) -> tuple[LinkVerdict, ...]:
        store = self.config.get("store")
        if store is None:
            raise ConfigError("The link lists are not configured. قوائم الروابط غير مهيأة.")
        lists = {item.id: item for item in await store.blocklists(ctx)}
        return tuple([await self._one(ctx, store, lists, url, by_agent) for url in urls])

    async def _one(self, ctx, store, lists, url: str, by_agent: bool) -> LinkVerdict:
        safe, reasons = await self._own(ctx, store, lists, url, by_agent)
        outside = self.config.get("outside")
        if safe is not False and outside is not None and _may_leave(url):
            try:
                if await outside.chosen(ctx):
                    (answer,) = await outside.check_links(ctx, (url,))
                    if answer.safe is not True:
                        safe = answer.safe
                        reasons = (*reasons, *answer.categories)
            except Exception as exc:  # noqa: BLE001 - no answer is unknown, never clean
                _log.warning("The outside link list gave no answer: %s", type(exc).__name__)
                safe, reasons = None, (*reasons, "outside_no_answer")
        return LinkVerdict(url, safe, reasons, self.option_id)

    async def _own(self, ctx, store, lists, url: str, by_agent: bool):
        parts, host = _host(url)
        labels = host.split(".")
        domains = tuple(".".join(labels[start:]) for start in range(len(labels) - 1))
        hits = await store.match_blocklists(ctx, "", None, domains) if domains else ()
        allowed = asked = False
        for hit in hits:
            found = lists.get(hit.list_id)
            # A list that is not found refuses: what it asks for is not known.
            action = ModerationAction.BLOCK if found is None else found.action
            if action in (ModerationAction.BLOCK, ModerationAction.IGNORE):
                return False, ("blocked_site",)
            if action is ModerationAction.ALLOW:
                allowed = allowed or found.workspace_id in (None, ctx.workspace_id)
            else:
                asked = True
        signals = address_signals(url)
        if signals:
            return None, signals
        if asked:
            return None, ("review_site",)
        if not allowed:
            return None, ("unknown_site",)
        if by_agent:
            documents = self.config.get("documents")
            if documents is None or not await documents.holds_address(ctx, url):
                return None, ("not_in_documents",)
        return True, ()


def _may_leave(url: str) -> bool:
    """Whether the address may be sent outside: a web address with no user name in it."""
    parts, host = _host(url)
    return (parts is not None and bool(host) and "@" not in parts.netloc
            and parts.scheme in ("", "http", "https") and len(url) <= _MOST_URL)


class GoogleWebRiskLinks(Adapter, LinkSafetyPort):
    """Google Web Risk, the Lookup API (``uris:search``).

    Off until the organisation gives its own API key
    (:class:`~kazsocial.modules.moderation.services.web_risk.WebRiskService`),
    and off while its profile switches the option off. ``config`` holds
    ``http``, ``secrets`` and ``keys`` (the moderation store). Only the address
    leaves, never the message, and the key goes in a header. No answer is
    unknown, never clean.
    """

    option_id = "moderation.links.google_web_risk"

    async def chosen(self, ctx: Context) -> bool:
        """Whether the organisation turned it on and nothing switched it off."""
        keys = self.config.get("keys")
        return keys is not None and await keys.web_risk_in_use(ctx) is not None

    async def check_links(
        self, ctx: Context, urls: tuple[str, ...], *, by_agent: bool = True,
    ) -> tuple[LinkVerdict, ...]:
        return tuple([await self._look(ctx, url) for url in urls])

    async def _look(self, ctx: Context, url: str) -> LinkVerdict:
        unknown = LinkVerdict(url, None, ("web_risk_no_answer",), self.option_id)
        try:
            keys = self.config.get("keys")
            stored = None if keys is None else await keys.web_risk_in_use(ctx)
            if stored is None or not _may_leave(url):
                return unknown
            key = await self.config["secrets"].resolve(  # type: ignore[attr-defined]
                ctx, SecretRef(SecretRefId(stored)))
            address = url.split("#", 1)[0]
            if "://" not in address:
                address = f"http://{address}"
            query = urlencode(
                [*(("threatTypes", item) for item in _WEB_RISK_TYPES), ("uri", address)])
            response = await self.config["http"].request(ctx, OutboundRequest(  # type: ignore[attr-defined]
                method="GET", url=f"{_WEB_RISK_URL}?{query}",
                headers={"x-goog-api-key": key.reveal()},
                timeout_s=5.0, max_bytes=64 * 1024,
                delivers_nothing=True,
            ))
            if response.status != 200:
                _log.warning("Web Risk answered %s", int(response.status))
                return unknown
            data = json.loads(response.body.decode("utf-8"))
            if data == {}:
                return LinkVerdict(url, True, (), self.option_id)
            threats = data["threat"]["threatTypes"]
            if not isinstance(threats, list) or not threats:
                return unknown
        except Exception as exc:  # noqa: BLE001 - the type only: a message may hold the address
            _log.warning("Web Risk gave no answer: %s", type(exc).__name__)
            return unknown
        return LinkVerdict(
            url, False, tuple(f"web_risk:{item}" for item in threats if item in _WEB_RISK_TYPES)
            or ("web_risk:other",), self.option_id)


class VirusTotalLinks(Adapter, LinkSafetyPort):
    """VirusTotal. Stub: every method raises NotWired.

    The VirusTotal API v3 URL reports.
    """

    option_id = "moderation.links.virustotal"

    async def check_links(
        self, ctx: Context, urls: tuple[str, ...], *, by_agent: bool = True,
    ) -> tuple[LinkVerdict, ...]:
        self._not_wired()


class UrlhausLinks(Adapter, LinkSafetyPort):
    """URLhaus. Stub: every method raises NotWired.

    abuse.ch's terms allow free use for not-for-profit purposes only, so it is
    not built (docs/progress-link-checks.md).
    """

    option_id = "moderation.links.urlhaus"

    async def check_links(
        self, ctx: Context, urls: tuple[str, ...], *, by_agent: bool = True,
    ) -> tuple[LinkVerdict, ...]:
        self._not_wired()
