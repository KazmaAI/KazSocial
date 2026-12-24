"""Configuration: the settings schema, where settings come from, per-tenant overrides and feature flags.

Settings are layered: shipped defaults, then a file (TOML or YAML), then environment variables
(``KAZSOCIAL_`` prefix), then the organisation's settings, then the workspace's. A secret is never a
setting: a setting holds a ``secret://<uuid>`` reference into the vault, and a literal secret is
refused by validation.
"""

from __future__ import annotations
