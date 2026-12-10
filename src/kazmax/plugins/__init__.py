"""Plugins and wiring: option id to adapter class, third-party packages, manifests and the supply chain.

:mod:`kazmax.plugins.wiring` turns an option id into its adapter class through the option's anchor in
the catalogue, or through the ``kazmax.adapters`` entry-point group for third-party adapters.
"""

from __future__ import annotations
