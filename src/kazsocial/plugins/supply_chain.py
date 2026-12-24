"""The supply chain: SBOMs, pinned and hash-checked dependencies, scans and signed images.

These run in the release pipeline and on the install (``kazsocial doctor``), off the event loop and with
a time bound. Their tools run with a minimal environment that holds no secret.
"""

from __future__ import annotations

import logging
from pathlib import Path

from kazsocial.kernel.errors import not_wired

logger = logging.getLogger(__name__)


def generate_sbom(target: Path, *, fmt: str = "cyclonedx-json") -> Path:
    """An SBOM of the wheel or image at *target* (CycloneDX 1.6 or SPDX 2.3)."""
    not_wired("security.sbom")


def verify_pins(lock_file: Path) -> list[str]:
    """Dependencies not pinned to one version with hashes, and installed packages that differ."""
    not_wired("security.dependency_pinning")


def scan_repository(root: Path) -> list[str]:
    """Secrets committed to the code or baked into an image layer."""
    not_wired("security.secret_scan.repository")


def audit_dependencies(lock_file: Path) -> list[str]:
    """Known vulnerabilities in the pinned dependencies (OSV)."""
    not_wired("security.vulnerability_scan")


def verify_image_signature(image: str) -> bool:
    """Whether a container image carries a valid cosign signature from the release workflow."""
    not_wired("security.image_signing")
