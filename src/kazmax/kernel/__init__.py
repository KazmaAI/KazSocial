"""The kernel: the only code every module may depend on (docs/08-modules.md).

It holds the module contract (:mod:`~kazmax.kernel.manifest`), the module
loader (:mod:`~kazmax.kernel.loader`), the registries that modules fill
(:mod:`~kazmax.kernel.registry`), the permit for outward actions
(:mod:`~kazmax.kernel.permit`) and the gates that hold modules to their
contract (:mod:`~kazmax.kernel.gates`).

Until step 3 of the move, ``kazmax.core`` and ``kazmax.ports.base`` are part
of the kernel too (:data:`KERNEL_PACKAGES`); they fold into this package then.
The kernel imports nothing from any module.
"""

from __future__ import annotations

from typing import Final

#: The packages that make up the kernel while the code moves.
KERNEL_PACKAGES: Final[tuple[str, ...]] = ("kazmax.kernel", "kazmax.core", "kazmax.ports.base")
