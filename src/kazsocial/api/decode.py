"""A domain record from a JSON body: only the named fields, each of its own type."""

from __future__ import annotations

import dataclasses
import types
import typing
from collections.abc import Mapping, Sequence
from datetime import date, datetime, time
from enum import Enum
from uuid import UUID

from kazsocial.api.http import ApiError

_TEXT = 20_000
_ITEMS = 500


def fields(cls: type, data: object, allowed: tuple[str, ...]) -> dict:
    """The fields of *cls* that *data* gives. A name that is not allowed is refused."""
    if not isinstance(data, Mapping) or set(data) - set(allowed):
        raise ApiError(400, "field.unknown")
    hints = typing.get_type_hints(cls)
    return {name: _value(hints[name], value, name) for name, value in data.items()}


def build(cls: type, data: object, allowed: tuple[str, ...], **fixed):
    """A *cls* from the body and what the server sets itself."""
    given = {**fields(cls, data, allowed), **fixed}
    for item in dataclasses.fields(cls):
        required = item.default is dataclasses.MISSING and item.default_factory is dataclasses.MISSING
        if required and item.name not in given:
            raise ApiError(400, f"field.{item.name}")
    try:
        return cls(**given)
    except (TypeError, ValueError):
        raise ApiError(400, "field.invalid") from None


def _value(kind, value: object, name: str):
    bad = ApiError(400, f"field.{name}")
    kind = getattr(kind, "__supertype__", kind)
    origin, args = typing.get_origin(kind), typing.get_args(kind)
    if origin in (typing.Union, types.UnionType):
        if value is None and type(None) in args:
            return None
        return _value(next(a for a in args if a is not type(None)), value, name)
    if origin in (tuple, frozenset, list, Sequence):
        if not isinstance(value, list) or len(value) > _ITEMS:
            raise bad
        items = [_value(args[0], item, name) for item in value]
        return frozenset(items) if origin is frozenset else tuple(items)
    if dataclasses.is_dataclass(kind):
        return build(kind, value, tuple(item.name for item in dataclasses.fields(kind)))
    if kind is bool or kind is int:
        if type(value) is not kind:
            raise bad
        return value
    if kind is float:
        if type(value) not in (int, float):
            raise bad
        return float(value)
    if not isinstance(value, str) or len(value) > _TEXT:
        raise bad
    try:
        if kind is str:
            return value
        if kind is UUID:
            return UUID(value)
        if kind is datetime:
            found = datetime.fromisoformat(value)
            if found.tzinfo is None:
                raise bad
            return found
        if kind is time:
            return time.fromisoformat(value)
        if kind is date:
            return date.fromisoformat(value)
        if isinstance(kind, type) and issubclass(kind, Enum):
            return kind(value)
    except ValueError:
        raise bad from None
    raise bad
