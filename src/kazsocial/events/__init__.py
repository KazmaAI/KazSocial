"""Domain events: the catalogue of event types and their wire formats.

Every change of state writes one event to the outbox (``domain_events``) in the same transaction.
Its type must be declared by a module and is read through :data:`kazsocial.events.catalog.EVENT_TYPES`.
"""

from __future__ import annotations
