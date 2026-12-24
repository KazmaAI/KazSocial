"""Checks an outside developer can run on a network module or a channel module.

The functions take a module and return problems. An empty list means the module
matches the contract. They do not change the gates.

``python -m kazsocial.testing`` loads modules from the ``kazsocial.modules`` entry
points, runs these checks beside the built-in modules, and applies migrations
on a disposable Postgres that listens on 127.0.0.1.
"""

from __future__ import annotations

from kazsocial.testing.channel import problems as channel_problems
from kazsocial.testing.network import problems as network_problems

__all__ = ["channel_problems", "network_problems"]
