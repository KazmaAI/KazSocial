"""Services: the framework's own work, composed from ports only.

A service never imports an adapter. It receives the ports it needs in its
constructor, so the same service runs with any wiring.
"""

from __future__ import annotations
