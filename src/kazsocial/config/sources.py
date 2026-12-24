"""Where settings come from: environment variables, a TOML or YAML file, and exports.

Environment variables use the ``KAZSOCIAL_`` prefix and ``__`` between nested keys
(``KAZSOCIAL_DATABASE__HOST``). A secret never arrives as a value: a setting holds a ``secret://``
reference, and the vault holds the value.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from pathlib import Path

from kazsocial.config.settings import Settings
from kazsocial.kernel.errors import not_wired

logger = logging.getLogger(__name__)

ENV_PREFIX = "KAZSOCIAL_"
ENV_NESTING = "__"


def from_environment(environ: Mapping[str, str], *, prefix: str = ENV_PREFIX) -> dict[str, object]:
    """The settings named in *environ*, as a nested mapping."""
    not_wired("config.env")


def from_toml(path: Path) -> dict[str, object]:
    """The settings in a TOML file (``tomllib``)."""
    not_wired("config.file.toml")


def from_yaml(path: Path) -> dict[str, object]:
    """The settings in a YAML file (safe loader only)."""
    not_wired("config.file.yaml")


def load(*, file: Path | None = None, environ: Mapping[str, str] | None = None) -> Settings:
    """Defaults, then *file*, then *environ*, validated; ``ConfigError`` listing every problem."""
    not_wired("config.env")


def export_settings(settings: Settings) -> dict[str, object]:
    """Settings as a mapping to back up or move; secrets stay ``secret://`` references."""
    not_wired("config.export")


def import_settings(data: Mapping[str, object]) -> Settings:
    """Settings from an export, validated before they apply."""
    not_wired("config.export")
