"""Mixed-direction text: readable and safe.

A handle, a number or an English word inside an Arabic sentence (and the
reverse) is wrapped in a directional isolate so it does not scramble the
sentence. Outside text may carry hidden direction controls that make it read
differently than it is (a spoofed link or name): those are removed before it
is shown or compared.
"""

from __future__ import annotations

_FSI = "⁨"  # first strong isolate
_PDI = "⁩"  # pop directional isolate

#: Explicit direction controls (embeddings, overrides, isolates, marks used to spoof).
_CONTROLS = frozenset("‪‫‬‭‮⁦⁧⁨⁩")


def isolate(text: str) -> str:
    """*text* wrapped so its direction does not leak into the sentence around it."""
    return f"{_FSI}{text}{_PDI}"


def strip_controls(text: str) -> str:
    """*text* without explicit direction overrides, embeddings or isolates."""
    return "".join(ch for ch in text if ch not in _CONTROLS)
