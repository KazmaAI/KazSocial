"""The kernel: the only code every module may depend on (docs/08-modules.md).

It holds the module contract (:mod:`~kazmax.kernel.manifest`), the module
loader (:mod:`~kazmax.kernel.loader`), the registries that modules fill
(:mod:`~kazmax.kernel.registry`), the permit for outward actions
(:mod:`~kazmax.kernel.permit`) and the gates that hold modules to their
contract (:mod:`~kazmax.kernel.gates`).

It also holds what every part of KazmaX shares: the request context
(:mod:`~kazmax.kernel.context`), ids, safe errors, action results, English
and Arabic text, paging, the one text normaliser, and the port and adapter
base classes (:mod:`~kazmax.kernel.base`). The kernel imports nothing from
any module, nor from any other part of KazmaX.
"""

from __future__ import annotations

from typing import Final

#: The packages that make up the kernel.
KERNEL_PACKAGES: Final[tuple[str, ...]] = ("kazmax.kernel",)
