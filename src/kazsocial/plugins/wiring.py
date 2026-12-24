"""Wiring: the one answer to "which class implements this option?".

An option of the catalogue names its adapter class in its ``py:`` anchor. A third-party adapter is
published in the ``kazsocial.adapters`` entry-point group under its option id. Either way the class must be
an :class:`~kazsocial.kernel.base.Adapter` whose ``option_id`` is that id.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping

from kazsocial.kernel.errors import ConfigError
from kazsocial.options.anchors import resolve_py
from kazsocial.options.model import Option
from kazsocial.plugins.entry_points import load_adapter_entry_point
from kazsocial.kernel.base import Adapter

logger = logging.getLogger(__name__)


def adapter_class(option_id: str, *, options: Mapping[str, Option] | None = None) -> type[Adapter]:
    """The adapter class of *option_id*; ``ConfigError`` when there is none or it does not match."""
    if options is None:
        from kazsocial.options.registry import by_id

        options = by_id()
    opt = options.get(option_id)
    if opt is not None:
        kind, _, target = opt.anchor.partition(":")
        if kind != "py":
            raise ConfigError(f"The option '{option_id}' is not an adapter (its anchor is a {kind}).")
        try:
            obj: object = resolve_py(target)
        except LookupError as exc:
            raise ConfigError(f"The adapter of option '{option_id}' cannot be found.") from exc
    else:
        obj = load_adapter_entry_point(option_id)
        if obj is None:
            raise ConfigError(f"No option or plugin adapter is called '{option_id}'.")
    if not (isinstance(obj, type) and issubclass(obj, Adapter)):
        raise ConfigError(f"The option '{option_id}' does not name an adapter class.")
    if getattr(obj, "option_id", None) != option_id:
        raise ConfigError(f"The adapter of option '{option_id}' declares a different option id.")
    return obj


def build_adapter(
    option_id: str,
    config: Mapping[str, object] | None = None,
    *,
    options: Mapping[str, Option] | None = None,
) -> Adapter:
    """An instance of *option_id*'s adapter with *config* (secrets in it are ``secret://`` references)."""
    return adapter_class(option_id, options=options)(config)
