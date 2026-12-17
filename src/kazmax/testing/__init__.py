"""Checks an outside developer can run on a network module or a channel module.

The functions take a module and return problems. An empty list means the module
matches the contract. They do not change the gates.
"""

from __future__ import annotations

from kazmax.testing.channel import problems as channel_problems
from kazmax.testing.network import problems as network_problems

__all__ = ["channel_problems", "network_problems"]
