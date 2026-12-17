"""The runtime has no port of its own.

It uses the network port, the channel port and the effect journal. Adapters
are built from the catalogue and injected into the services that already
exist. A lower module cannot import this one.
"""

from __future__ import annotations
