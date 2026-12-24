"""One option per capability. Titles are English and Arabic."""

from __future__ import annotations

from kazsocial.kernel.i18n import Bilingual as B
from kazsocial.kernel.options import Option, Status

_AREA = "matrix.network"
_PKG = "kazsocial_matrix_network"

OPTIONS = (
    Option("matrix.network", _AREA, B("Matrix", "ماتريكس"),
           f"py:{_PKG}.adapters.network:MatrixNetwork", status=Status.WIRED,
           notes="Direct, unencrypted rooms. Receives by polling /sync."),
    Option("matrix.private_note", _AREA, B("A direct message", "رسالة مباشرة"),
           f"py:{_PKG}.kinds:INTERACTION_KINDS", status=Status.WIRED),
    Option("matrix.floor.after_they_wrote", _AREA,
           B("Answer only a person who wrote first", "لا يُرد إلا على من كتب أولا"),
           f"py:{_PKG}.kinds:FLOORS", status=Status.WIRED),
    Option("matrix.held.encrypted_rooms", _AREA,
           B("End-to-end encrypted rooms are not supported.",
             "الغرف المشفرة من الطرف إلى الطرف غير مدعومة."),
           f"py:{_PKG}.kinds:HELD"),
    Option("matrix.table.tokens", _AREA, B("Account credentials", "بيانات اعتماد الحساب"),
           "table:matrix_tokens", status=Status.WIRED),
)
