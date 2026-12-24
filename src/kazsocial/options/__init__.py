"""The catalogue of every option KazSocial offers, declared from day 0.

An option is one thing the framework can do or connect to: a chat app, a
model provider, an X API operation, a retention rule, a sign-in method.
Each has a stable id, an area, a title in English and Arabic, an *anchor*
(where it lives in the code) and a status:

* ``wired``: it works.
* ``stub``: its contract and class exist; calling it raises ``NotWired``.

The catalogue is the source of truth. ``docs/05-options-catalog.md`` is
generated from it (``scripts/gen_catalog.py``), and the tests in
``tests/test_gates.py`` hold the catalogue, the code and the database
schema to each other.
"""

from __future__ import annotations
