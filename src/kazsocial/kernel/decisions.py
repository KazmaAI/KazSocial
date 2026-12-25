"""The contract decisions this KazSocial knows, as data a wheel carries.

``docs/04-decisions.md`` is the human record in the repository, and a wheel
contains ``src/kazsocial`` only. A module outside this repository records its
own decision in a ``decisions.md`` beside its ``module.toml``, with the same
table: a row whose first cell is the number and whose last cell says
**Decided**.
"""

from __future__ import annotations

#: The shape of the record. It rises when an existing line changes meaning.
DECISIONS_VERSION = 1

#: The numbers marked **Decided** in docs/04-decisions.md.
DECIDED: frozenset[int] = frozenset({1, 9, 10, 11, 12, 13, 14, 15, 16})
