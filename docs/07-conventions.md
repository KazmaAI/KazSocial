# How to write a port, an adapter, a service and an option

Read [docs/06-architecture.md](06-architecture.md) first.

## Every Python file

- It starts with a docstring that says what the module is, then
  `from __future__ import annotations`.
- It uses type hints everywhere, and docstrings on public classes and functions.
- It uses `logger = logging.getLogger(__name__)` when it logs.
- Third-party packages are imported only by adapters, inside the method that
  needs them, never at module top. A vendor SDK lives in one adapter package
  (`SDK_HOMES` in `src/kazmax/options/gates.py`). For example, X's official
  SDK, `xdk`, is used only in `kazmax.modules.networks.x.adapters`, behind `XApiPort`; see
  [AGENTS.md](../AGENTS.md), "The X API client".
- Lines are at most 110 characters.

## A port

```python
"""Control channels: the chat apps people use to steer KazmaX."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass

from kazmax.kernel.context import Context
from kazmax.kernel.base import Port, tenantless


@dataclass(frozen=True, slots=True)
class OutgoingCard:
    """A message with buttons."""
    text: str
    buttons: tuple[str, ...] = ()


class ChannelPort(Port):
    """One chat app."""

    @abstractmethod
    async def send_card(self, ctx: Context, chat_id: str, card: OutgoingCard) -> str:
        """Send *card*; return the chat app's message id."""

    @tenantless
    @abstractmethod
    async def parse_webhook(self, headers: dict[str, str], body: bytes) -> object:
        """Turn a raw webhook into an incoming message, before the tenant is known."""
```

- Value types (`dataclass(frozen=True, slots=True)`) and enums live next to
  their port.
- Typed ids for the area live there too:
  `XAccountId = NewType("XAccountId", UUID)`.
- A port covers its whole area from day 0. Every operation the area will
  ever need is an abstract method now, even if no adapter will be wired for
  a long time.

## An adapter (a stub until it is wired)

```python
"""Microsoft Teams, through the Bot Framework."""

from __future__ import annotations

from kazmax.kernel.context import Context
from kazmax.kernel.base import Adapter
from kazmax.modules.channels.ports import ChannelPort, OutgoingCard


class TeamsChannel(Adapter, ChannelPort):
    """Microsoft Teams. Stub: every method raises NotWired."""

    option_id = "channel.teams"

    async def send_card(self, ctx: Context, chat_id: str, card: OutgoingCard) -> str:
        self._not_wired()

    async def parse_webhook(self, headers: dict[str, str], body: bytes) -> object:
        self._not_wired()
```

- One adapter class is one option, and its `option_id` is that option's id.
- The constructor is `Adapter`'s own: `(config=None)`. Do not override it in
  a stub.
- A stub method's body is `self._not_wired()` and nothing else.
- Its docstring names the official API or protocol it will use, so whoever
  wires it knows where to start.

## A service

```python
class ApprovalService:
    """Asks for approval and records decisions."""

    def __init__(self, approvals: ApprovalPort, channels: ChannelPort, events: EventPort) -> None:
        ...

    async def request(self, ctx: Context, draft_id: UUID) -> UUID:
        not_wired("approvals.request")
```

Services take ports, never adapters. A stub service method calls
`kazmax.kernel.errors.not_wired("<option id>")`.

## An option

Declare each option once, in your area file
(`src/kazmax/options/areas/<part>.py`), in the tuple `OPTIONS`:

```python
from kazmax.kernel.i18n import Bilingual as B
from kazmax.options.model import Area, Option

OPTIONS: tuple[Option, ...] = (
    Option("channel.teams", Area.CHANNELS, B("Microsoft Teams", "مايكروسوفت تيمز"),
           "py:kazmax.modules.channels.teams.adapters.teams:TeamsChannel",
           notes="Bot Framework; approval cards as Adaptive Cards."),
)
```

- **Ids** are dotted lowercase, using the prefixes below. Once an id is
  published it never changes.
- **Titles** are short, in English and in real Arabic: a translation, not a
  transliteration. Use Gulf-neutral Modern Standard Arabic.
- **Anchors** take one of three forms: `py:<module>:<name>` for a class,
  function or method (`py:kazmax.modules.governor.services.service:ApprovalService.request`);
  `table:<name>` for a table named in the data model; or `xop:<operationId>`
  for an X API operation.
- **`requires`** lists other option ids the option needs.
- **The rule of thumb:** an adapter, a service method, a policy, a setting
  family or a table that a person would recognise as a capability is an
  option. A helper is not.

### Id prefixes

| Part | Prefixes |
|---|---|
| Core | `core.` |
| X | `x.account.`, `x.auth.`, `x.api.`, `x.workflow.`, `x.sim.` |
| People | `tenancy.`, `identity.`, `authz.`, `approvals.`, `channel.`, `notify.`, `api.`, `ui.`, `i18n.`, `a11y.` |
| Intelligence | `agent.`, `behaviour.`, `memory.`, `knowledge.`, `model.`, `tool.`, `moderation.`, `analytics.`, `eval.` |
| Platform | `storage.`, `vector.`, `objects.`, `cache.`, `secrets.`, `jobs.`, `schedule.`, `effects.`, `security.`, `privacy.`, `audit.`, `events.`, `observability.`, `metering.`, `config.`, `deploy.`, `plugins.` |

## Tests

- Your part's tests live in `tests/test_<part>_*.py`. They need no network,
  no database and no outside service.
- `tests/test_gates.py` checks the whole catalogue. Run it with
  `.venv\Scripts\python.exe -m pytest`.
- Table anchors pass only once the platform part's migrations exist. Until
  then, check the table names against the data model in
  [docs/06-architecture.md](06-architecture.md).
