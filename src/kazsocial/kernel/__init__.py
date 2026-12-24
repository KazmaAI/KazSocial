"""The kernel: the only code every module may depend on (docs/08-modules.md).

It holds the module contract (:mod:`~kazsocial.kernel.manifest`), the module
loader (:mod:`~kazsocial.kernel.loader`), the registries that modules fill
(:mod:`~kazsocial.kernel.registry`), the permit for outward actions
(:mod:`~kazsocial.kernel.permit`) and the gates that hold modules to their
contract (:mod:`~kazsocial.kernel.gates`).

It also holds what every part of KazSocial shares: the request context
(:mod:`~kazsocial.kernel.context`), ids, safe errors, action results, English
and Arabic text, paging, the one text normaliser, and the port and adapter
base classes (:mod:`~kazsocial.kernel.base`). The kernel imports nothing from
any module, nor from any other part of KazSocial.
"""

from __future__ import annotations

from typing import Final

#: The packages that make up the kernel.
KERNEL_PACKAGES: Final[tuple[str, ...]] = ("kazsocial.kernel",)
