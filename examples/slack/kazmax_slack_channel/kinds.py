"""A staff channel registers no network, no interaction kind and no floor.

Section 5 of the developer guide says a staff channel has no floors of its
own. Slack's rules are recorded in ``examples/slack/TERMS.md``, with the
page and the date. They are not declared here. ``floors`` and ``check``
belong to ``NetworkPort``, and this module does not implement that port.
"""

from __future__ import annotations
