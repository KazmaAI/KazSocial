"""KazmaX: an AI agent on X with memory, controlled from chat apps.

Every option the framework will ever offer is declared from day 0 in
:mod:`kazmax.options` and has its place in the code. An option is either
*wired* (it works) or a *stub* (its contract and class exist, and calling it
raises :class:`kazmax.kernel.errors.NotWired`). Wiring an option never changes
the core: see ``docs/06-architecture.md``.
"""

from __future__ import annotations

__version__ = "0.0.0"
