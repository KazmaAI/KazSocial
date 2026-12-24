"""The public REST API contract, with no web framework.

* :mod:`kazsocial.api.contract`: what a route is, and the rules every route
  follows (versioning, cursor pagination, idempotency keys, rate limits,
  scopes, errors).
* :mod:`kazsocial.api.groups`: the route groups, one option each.
* :mod:`kazsocial.api.resources`: every resource of every area, one per table of
  the data model (or a stated reason why a table has none).
* :mod:`kazsocial.api.routes`: the route table built from them, plus the routes
  that are not resources (sign-in, OAuth, SCIM, incoming webhooks...).

The organisation of a call always comes from its credential, never from a
header or a path the caller chooses.
"""

from __future__ import annotations
