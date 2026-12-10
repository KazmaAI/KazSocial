"""Version compatibility of plugins with this KazmaX."""

from __future__ import annotations

from kazmax.kernel.errors import not_wired


def is_compatible(kazmax_requires: str, kazmax_version: str) -> bool:
    """Whether *kazmax_version* satisfies a plugin's specifier (PEP 440, such as ``>=0.4,<0.6``)."""
    not_wired("plugins.compatibility")
