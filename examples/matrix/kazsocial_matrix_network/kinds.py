"""The network id, kinds, floors and held ids.

Sources, read on 24 December 2026:

* https://matrix.org/legal/terms-and-conditions/ (matrix.org homeserver terms,
  effective 14 August 2025). Clause 7.1 forbids "unsolicited or bulk
  communications to anyone", and use that overburdens or impairs the service.
* https://matrix.org/legal/code-of-conduct/ (2.0.0). Harassment includes
  continued one-to-one communication after a request to stop.
* https://spec.matrix.org/latest/client-server-api/ : ``m.notice`` is the type
  for automated clients, and must never trigger an automatic reply.

An organisation may run its own homeserver. Its terms were not read here.
"""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.registry import Declaration

INTAKE = "polling"

NETWORKS = (Declaration("matrix.network", B("Matrix", "ماتريكس")),)

INTERACTION_KINDS = (
    Declaration("matrix.private_note", B("A direct message", "رسالة مباشرة")),
)

# Only direct rooms: the one action is the shared private send, already declared.
ACTION_KINDS: tuple[Declaration, ...] = ()
FLOW_ACTIONS: tuple[Declaration, ...] = ()
PUBLIC_ACTIONS: tuple[Declaration, ...] = ()

FLOORS = (
    Declaration(
        "matrix.floor.after_they_wrote",
        B("Answer only a person who wrote first", "لا يُرد إلا على من كتب أولا"),
        "No unsolicited communications. https://matrix.org/legal/terms-and-conditions/ "
        "clause 7.1, read 24 December 2026.",
    ),
)

HELD = (
    Declaration(
        "matrix.held.encrypted_rooms",
        B("End-to-end encrypted rooms are not supported.",
          "الغرف المشفرة من الطرف إلى الطرف غير مدعومة."),
    ),
)

ACTION_METHODS = (
    ("conversations.send_private", "send_private", "conversation"),
)
