"""What the model providers share: one call over the pinned client, and safe errors.

A provider makes exactly one attempt; the gateway decides what is tried again.
A failure is one of the kernel's errors, and none carries the provider's own
text, the address's query or the key:

* ``RefusedBeforeEffect``: the provider answered that it did nothing
  (``rate_limited``, ``server_error``, ``model_quota``, ``model_credentials``,
  ``model_request``);
* ``DeliveryNotStarted``: nothing left;
* ``DeliveryUnknown``: the request left and no usable answer came back.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

from kazsocial.kernel.context import Context
from kazsocial.kernel.effects import MAX_DEFER_S
from kazsocial.kernel.errors import ConfigError, DeliveryUnknown, RefusedBeforeEffect
from kazsocial.modules.models.ports import ChatRequest, PartKind, ResponseFormatKind
from kazsocial.modules.security.ports import OutboundRequest, SecretRef, parse_secret_uri

DEFAULT_TIMEOUT_S = 60.0
#: A model name that goes into a path or a body. No slash enters a path.
_PATH_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]*")


def refuse(english: str, arabic: str, reason: str) -> RefusedBeforeEffect:
    return RefusedBeforeEffect(f"{english} {arabic}", reason=reason)


def require_model(model: str) -> str:
    """The model the organisation chose. The code has no default."""
    if not model:
        raise refuse("No model is chosen.", "لم يُختَر نموذج.", "model_request")
    return model


def require_path_name(model: str) -> str:
    """A model name that is safe as one segment of a path."""
    if not _PATH_NAME.fullmatch(require_model(model)):
        raise refuse("The model name is not valid.", "اسم النموذج غير صحيح.", "model_request")
    return model


def text_of(message: object) -> str:
    """The message's text, exactly as the caller fenced it. Media is not wired."""
    if any(part.kind is not PartKind.TEXT for part in message.parts):  # type: ignore[attr-defined]
        raise refuse(
            "Only text can be sent to this model.", "لا يمكن إرسال غير النص إلى هذا النموذج.",
            "model_request",
        )
    return "".join(part.text for part in message.parts)  # type: ignore[attr-defined]


def arguments(arguments_json: str) -> dict:
    """A tool call's arguments as an object."""
    try:
        found = json.loads(arguments_json or "{}")
    except ValueError:
        found = None
    if not isinstance(found, dict):
        raise refuse("A tool call's arguments are not valid.", "مدخلات استدعاء الأداة غير صحيحة.",
                     "model_request")
    return found


def schema_name(request: ChatRequest) -> str:
    return request.response_format.name or "answer"


def schema_of(request: ChatRequest) -> Mapping[str, object] | None:
    """The asked JSON schema, or None when none was asked for."""
    wanted = request.response_format
    if wanted.kind is not ResponseFormatKind.JSON_SCHEMA:
        return None
    if not wanted.schema:
        raise refuse("The answer's schema is missing.", "مخطط الإجابة مفقود.", "model_request")
    return wanted.schema


def _base(config: Mapping[str, object], default: str) -> str:
    base = str(config.get("base_url") or default).rstrip("/")
    try:
        parts = urlsplit(base)
        _ = parts.port
    except ValueError:
        parts = None
    if (parts is None or parts.scheme not in {"http", "https"} or not parts.hostname
            or parts.username or parts.password or parts.query or parts.fragment):
        raise ConfigError("The model's address is not valid. عنوان النموذج غير صحيح.")
    return base


async def _key(ctx: Context, config: Mapping[str, object], required: bool) -> str:
    """The key, read for this one call. It is never kept."""
    ref = config.get("secret_ref")
    if not ref:
        if required:
            raise ConfigError("The model's key is not set. مفتاح النموذج غير مضبوط.")
        return ""
    vault = config.get("secrets")
    if vault is None:
        raise ConfigError("The vault is not configured. الخزنة غير مهيأة.")
    if not isinstance(ref, SecretRef):
        ref = parse_secret_uri(str(ref))
    return (await vault.resolve(ctx, ref)).reveal()  # type: ignore[attr-defined]


def _retry_after(headers: Mapping[str, str], body: bytes) -> datetime | None:
    """When the provider says to ask again: the header, or Google's retry delay."""
    now = datetime.now(timezone.utc)
    value = str(headers.get("retry-after", "")).strip()
    seconds: float | None = None
    if value.isascii() and value.isdigit():
        seconds = float(value)
    elif value:
        try:
            seconds = (parsedate_to_datetime(value) - now).total_seconds()
        except (TypeError, ValueError):
            seconds = None
    else:
        found = re.search(rb'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', body)
        seconds = float(found.group(1)) if found else None
    if seconds is None:
        return None
    return now + timedelta(seconds=min(max(seconds, 0.0), MAX_DEFER_S))


def _failure(status: int, headers: Mapping[str, str], body: bytes) -> Exception:
    again = str(headers.get("x-should-retry", "")).lower() != "false"
    if status == 429:
        # A used-up spending cap answers 429 too, and asking again does not help.
        spent = b"enforced_spend_limit_reached" in body or not again
        return RefusedBeforeEffect(
            "The model provider asks to wait. يطلب مزوّد النموذج الانتظار.",
            reason="model_quota" if spent else "rate_limited", not_before=_retry_after(headers, body),
        )
    if status in {503, 529}:
        return RefusedBeforeEffect(
            "The model provider is overloaded. مزوّد النموذج مثقل.",
            reason="server_error", not_before=_retry_after(headers, body),
        )
    if status >= 500 or status == 408:
        return DeliveryUnknown(
            f"The model provider failed ({status}). تعذّر مزوّد النموذج."
        )
    if status in {401, 403}:
        return refuse("The model provider refused the key.", "رفض مزوّد النموذج المفتاح.",
                      "model_credentials")
    return refuse(f"The model provider refused the request ({status}).", "رفض مزوّد النموذج الطلب.",
                  "model_request")


async def post(
    ctx: Context, config: Mapping[str, object], *, default_base: str, path: str, body: dict,
    key_header: str, key_prefix: str = "", key_required: bool = True,
    headers: Mapping[str, str] | None = None, timeout_s: float | None = None,
) -> tuple[dict, str | None]:
    """One call. The answer's object and the provider's request id."""
    http = config.get("http")
    if http is None:
        raise ConfigError("The HTTP client is not configured. عميل HTTP غير مهيأ.")
    url = _base(config, default_base) + path
    sent = {"content-type": "application/json", **(headers or {})}
    key = await _key(ctx, config, key_required)
    if key:
        sent[key_header] = key_prefix + key
    timeout = timeout_s if timeout_s is not None else config.get("timeout_s", DEFAULT_TIMEOUT_S)
    response = await http.request(ctx, OutboundRequest(  # type: ignore[attr-defined]
        method="POST", url=url, headers=sent, body=json.dumps(body).encode("utf-8"),
        timeout_s=float(timeout),  # type: ignore[arg-type]
        # The pinned client refuses private addresses unless the operator allowed them.
        allow_http=url.startswith("http:") and bool(config.get("allow_private", False)),
        allow_private=bool(config.get("allow_private", False)),
        local_only=bool(config.get("local_only", False)),
        delivers_nothing=True,  # a generation publishes nothing
    ))
    if not 200 <= response.status < 300:
        raise _failure(response.status, response.headers, response.body)
    try:
        data = json.loads(response.body.decode("utf-8"))
    except (UnicodeError, ValueError):
        data = None
    if not isinstance(data, dict):
        raise unreadable()
    return data, response.headers.get("request-id") or response.headers.get("x-request-id")


def unreadable() -> DeliveryUnknown:
    return DeliveryUnknown("The model's answer could not be read. تعذّرت قراءة إجابة النموذج.")


def count(value: object) -> int:
    """A token count from an answer; 0 when it is not one."""
    return value if type(value) is int and value > 0 else 0


# -- a structured answer --------------------------------------------------------

_TYPES: dict[str, tuple[type, ...]] = {
    "object": (dict,), "array": (list,), "string": (str,), "boolean": (bool,),
    "integer": (int,), "number": (int, float), "null": (type(None),),
}
#: Keywords that describe and do not constrain.
_NOTES = frozenset({"title", "description", "default", "examples", "$schema"})
_CHECKED = frozenset({"type", "properties", "required", "additionalProperties", "items", "enum"})


def _matches(value: object, schema: object) -> bool:
    """True only when *value* is proven to match. A keyword not checked here is no proof."""
    if not isinstance(schema, Mapping) or set(schema) - _NOTES - _CHECKED:
        return False
    kind = schema.get("type")
    if kind is not None:
        kinds = [kind] if isinstance(kind, str) else list(kind)  # type: ignore[call-overload]
        if not any(
            isinstance(value, _TYPES.get(k, ())) and (k == "boolean" or not isinstance(value, bool))
            for k in kinds
        ):
            return False
    if "enum" in schema and not any(
        type(value) is type(item) and value == item for item in schema["enum"]  # type: ignore[union-attr]
    ):
        return False
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        if any(name not in value for name in schema.get("required", ())):  # type: ignore[union-attr]
            return False
        extra = schema.get("additionalProperties", True)
        for name, item in value.items():
            if name in properties:  # type: ignore[operator]
                if not _matches(item, properties[name]):  # type: ignore[index]
                    return False
            elif extra is not True and (extra is False or not _matches(item, extra)):
                return False
    if isinstance(value, list) and "items" in schema:
        return all(_matches(item, schema["items"]) for item in value)
    return True


def structured(request: ChatRequest, text: str) -> dict | None:
    """The answer as an object, when it matches the asked schema."""
    schema = schema_of(request)
    if schema is None:
        return None
    try:
        found = json.loads(text)
    except ValueError:
        return None
    return found if isinstance(found, dict) and _matches(found, schema) else None
