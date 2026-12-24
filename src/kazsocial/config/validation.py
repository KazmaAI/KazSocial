"""Validation of settings: every problem is reported at once, and no literal secret is accepted."""

from __future__ import annotations

from collections.abc import Mapping

from kazsocial.config.settings import Settings
from kazsocial.kernel.errors import not_wired

#: Options allowed only in development mode.
DEVELOPMENT_ONLY_OPTIONS: frozenset[str] = frozenset({
    "storage.sqlite_dev", "secrets.env", "objects.scan.none", "jobs.memory",
})


def validate(settings: Settings) -> list[str]:
    """Every problem with *settings*: unknown options, development-only options in production,
    missing references, out-of-range values. Empty when they hold."""
    not_wired("config.validation")


def literal_secrets(data: Mapping[str, object]) -> list[str]:
    """Dotted keys whose value looks like a secret but is not a ``secret://`` reference."""
    not_wired("config.secret_refs_only")
