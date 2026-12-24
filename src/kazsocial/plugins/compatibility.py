"""Version compatibility of plugins with this KazSocial."""

from __future__ import annotations

from kazsocial.kernel.errors import not_wired


def is_compatible(kazsocial_requires: str, kazsocial_version: str) -> bool:
    """Whether *kazsocial_version* satisfies a plugin's specifier (PEP 440, such as ``>=0.4,<0.6``)."""
    not_wired("plugins.compatibility")
