"""What an option is: one capability, declared once, with its place in the code.

Today's areas declare their options in ``kazsocial.options.areas``; a module
declares its own in its ``options.py`` (docs/08-modules.md). ``kazsocial.options.model``
re-exports these types until ``kazsocial.options`` folds into the kernel.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from kazsocial.kernel.i18n import Bilingual


class Status(StrEnum):
    """Whether the option's class does its work.

    ``STUB``: the class exists. A pure port method may already answer from
    its inputs. A method that would reach another system raises ``NotWired``
    and does not send. ``WIRED``: the option does its work. The check still
    builds the class and runs the same behaviour tests. It no longer skips
    the class, and it no longer demands ``NotWired`` from a method that
    returns.
    """

    WIRED = "wired"
    STUB = "stub"


@dataclass(frozen=True, slots=True)
class Option:
    """One option of the framework.

    ``area`` is one of today's areas (``kazsocial.options.model.Area``), or, for an
    option a module declares, that module's id.

    ``anchor`` says where the option lives, in one of three forms:

    * ``py:<module>:<qualified name>``: a class, function or method;
    * ``table:<name>``: a table that a migration creates, legacy or a module's;
    * ``xop:<operationId>``: an operation in ``kazsocial/modules/networks/x/adapters/operations.json``.
    """

    id: str
    area: str
    title: Bilingual
    anchor: str
    status: Status = Status.STUB
    #: Other options this one needs, by id.
    requires: tuple[str, ...] = ()
    #: One line on what it is, where it comes from or what limits it.
    notes: str = ""
    #: True when a model provider runs on the organisation's machine.
    #: False means outside, including when that is not known.
    local: bool = False
    #: The action kind this option governs. Empty when it governs none.
    action: str = ""
