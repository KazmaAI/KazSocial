"""Authorisation catalogue: the permissions and the built-in roles. It imports only the core.

* :data:`kazmax.authz.permissions.PERMISSIONS` lists every action of every
  area, with its name in English and Arabic.
* :data:`kazmax.authz.roles.BUILTIN_ROLES` are the roles every organisation
  starts with; custom roles are made from the same permissions.

The one decision service every surface asks is
:class:`kazmax.services.identity.access.AuthzService`.
"""

from __future__ import annotations
