"""Plugin manifests (``kazmax-plugin.toml``), their signatures and the install's allowlist."""

from __future__ import annotations

import logging
from pathlib import Path

from kazmax.kernel.errors import not_wired
from kazmax.modules.plugins.ports import PluginManifest

logger = logging.getLogger(__name__)

MANIFEST_FILE = "kazmax-plugin.toml"


def load_manifest(package_dir: Path) -> PluginManifest:
    """The manifest of an installed plugin; ``ConfigError`` when it is missing or invalid."""
    not_wired("plugins.manifest.load")


def verify_signature(manifest: PluginManifest, distribution: Path) -> bool:
    """Whether the distribution is signed by its publisher (Sigstore), when signatures are required."""
    not_wired("plugins.signatures")


def is_allowed(name: str, version: str, *, allowlist: tuple[str, ...]) -> bool:
    """Whether the install allows this plugin (``name`` or ``name==version`` entries)."""
    not_wired("plugins.allowlist")
