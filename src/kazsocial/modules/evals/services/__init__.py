"""Evaluation: how well the agent works, measured the same way every time.

Suites of cases (golden sets) run against the agent with the tenant's routes
and prompt versions. Reply quality is measured in English and in Arabic,
safety and memory have their own suites, a prompt change is compared with
the version before it, and an LLM judge is checked by a second judge and by
people. A sealed suite is never shown to a model; it is only scored.

Evaluation never posts: a run's drafts go nowhere outside the results.
"""

from __future__ import annotations
