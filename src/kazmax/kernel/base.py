"""The base of every port and every adapter.

Rules every port follows (``tests/test_gates.py`` checks them):

* Every abstract method is ``async def``.
* Its first parameter after ``self`` is ``ctx: Context``, unless the method is
  marked :func:`tenantless` (it runs before an organisation is known, such as
  resolving a sign-in or receiving a raw webhook).
* Every adapter class sets ``option_id`` to its option in the catalogue,
  takes an optional config mapping and nothing else in its constructor, and,
  while it is a stub, raises ``NotWired`` from every method.
"""

from __future__ import annotations

from abc import ABC
from collections.abc import Callable, Mapping
from typing import Any, ClassVar, NoReturn, TypeVar

from kazmax.kernel.errors import NotWired

F = TypeVar("F", bound=Callable[..., Any])


def tenantless(func: F) -> F:
    """Mark a port method that runs before any organisation is known."""
    func.__kazmax_tenantless__ = True  # type: ignore[attr-defined]
    return func


def is_tenantless(func: Callable[..., Any]) -> bool:
    return bool(getattr(func, "__kazmax_tenantless__", False))


class Port(ABC):
    """A contract. Subclass it in ``kazmax.ports.<area>`` with abstract async methods."""


class Adapter:
    """An implementation of one or more ports, and one option of the catalogue."""

    #: The id of this adapter's option in the catalogue.
    option_id: ClassVar[str]

    def __init__(
        self, config: Mapping[str, object] | None = None, *, registries: object | None = None,
    ) -> None:
        self.config: dict[str, object] = dict(config or {})
        #: The registries built at start. None until the composition root passes them.
        self.registries = registries

    def _not_wired(self) -> NoReturn:
        raise NotWired(self.option_id)
