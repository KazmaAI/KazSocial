"""Ports: the contracts between KazSocial and everything it talks to or stores in.

A port is an abstract class. Each option that implements it is an adapter
under ``kazsocial.adapters``. Services and the agent depend only on ports, so
switching or adding an adapter never changes them.
"""

from __future__ import annotations
