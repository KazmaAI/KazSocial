"""Meta's Graph API over the core's HTTP client, and the webhook envelope.

Read on 25 December 2026; docs/progress-meta-social.md lists the pages. No
address, token or body of a request is put in an error or a log.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode

from kazsocial.kernel.effects import Outcome
from kazsocial.kernel.errors import (
    ConfigError, CredentialsRefused, DeliveryNotStarted, RefusedBeforeEffect,
)
from kazsocial.modules.security.ports import OutboundRequest

HOST = "https://graph.facebook.com"
VERSION = "v27.0"
#: Meta's pages name no time to wait after code 613; this is the module's choice.
RATE_WAIT_S = 60
#: The publishing limit is a moving 24 hours; it is looked at again in an hour.
LIMIT_WAIT_S = 3600


async def call(
    config, ctx, method: str, path: str, params: dict[str, str], body: object = None,
    delivers_nothing: bool = False,
) -> tuple[int, dict]:
    """One request. Status 0 means no answer was read; nothing is sent again."""
    base = str(config.get("base_url") or HOST).rstrip("/")
    address = f"{base}/{VERSION}/" + "/".join(quote(part, safe="") for part in path.split("/"))
    request = OutboundRequest(
        method=method, url=f"{address}?{urlencode(params)}",
        headers={} if body is None else {"Content-Type": "application/json"},
        body=None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8"),
        allow_http=base.startswith("http://127.0.0.1"),
        allow_private=bool(config.get("allow_private")),
        delivers_nothing=delivers_nothing,
    )
    try:
        response = await config["http"].request(ctx, request)
    except DeliveryNotStarted:
        raise
    except (ConfigError, TimeoutError, OSError):
        return 0, {}
    try:
        data = json.loads(response.body)
    except (ValueError, TypeError, RecursionError):
        data = {}
    return int(response.status), data if isinstance(data, dict) else {}


def _error(data: dict) -> dict:
    error = data.get("error")
    return error if isinstance(error, dict) else {}


def _stop(status: int, data: dict) -> None:
    """Raise what ends every call alike: a dead token, or a rate limit."""
    if not 400 <= status < 500:
        return
    code = _error(data).get("code")
    # No page read names a signal that the owner withdrew consent: subcode 458
    # is also what a new user gets. So nothing here erases.
    if code == 190:
        raise CredentialsRefused(
            "Meta refused the access token. رفضت ميتا رمز الوصول.")
    if code == 613:
        raise limited(RATE_WAIT_S)
    # The daily publishing limit, from Instagram's error codes page.
    if code == 9 and _error(data).get("error_subcode") == 2207042:
        raise limited(LIMIT_WAIT_S)


def limited(wait_s: int) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(
        "Meta's rate limit. حد الطلبات لدى ميتا.", reason="rate_limited",
        not_before=datetime.now(timezone.utc) + timedelta(seconds=wait_s),
    )


def read(status: int, data: dict) -> dict:
    """The answer of a request that delivers nothing, or a refusal."""
    _stop(status, data)
    if 200 <= status < 300 and "error" not in data:
        return data
    if 400 <= status < 500:
        raise RefusedBeforeEffect(
            "Meta refused the request. رفضت ميتا الطلب.", reason="platform_refused")
    raise RefusedBeforeEffect(
        "Meta gave no usable answer. لم تقدم ميتا جوابا صالحا.", reason="could_not_tell")


def sent(status: int, data: dict) -> tuple[Outcome, str]:
    """What a write's answer says, and a detail with no content."""
    _stop(status, data)
    if 200 <= status < 300 and "error" not in data:
        return Outcome.DONE, ""
    code = _error(data).get("code")
    detail = f"status {status}" + (f", code {code}" if type(code) is int else "")
    return (Outcome.REFUSED if 400 <= status < 500 else Outcome.UNKNOWN), detail


def text_of(value: object) -> str:
    return value if isinstance(value, str) else ""


def when(stamp: object) -> datetime | None:
    """Milliseconds as a whole number. A time ahead of now counts as now."""
    if type(stamp) is not int:
        return None
    try:
        at = datetime.fromtimestamp(stamp / 1000, timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
    return min(at, datetime.now(timezone.utc))


def entries(body: bytes, obj: str) -> list[dict]:
    """The entries of a webhook about *obj* that name their account, or nothing."""
    try:
        data = json.loads(
            bytes(body).decode("utf-8"),
            parse_int=lambda digits: int(digits) if len(digits) < 20 else None,
        )
        if data["object"] != obj:
            return []
        return [item for item in data["entry"]
                if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"]]
    except (ValueError, KeyError, TypeError, RecursionError):
        return []


def objects(value: object) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def inner(value: dict, name: str) -> dict:
    found = value.get(name)
    return found if isinstance(found, dict) else {}
