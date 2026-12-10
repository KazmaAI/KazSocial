# Rules for agents working on KazmaX

KazmaX (a temporary name) is an open-source framework for an AI agent on X
with memory, controlled from chat apps, for companies, government bodies and
individuals. It is independent of Kazma: it imports nothing from Kazma.

Read before changing code:
- [docs/06-architecture.md](docs/06-architecture.md): layers, rules, data model, events.
- [docs/07-conventions.md](docs/07-conventions.md): how to write a port, adapter, service and option.

These rules bind every agent. The tests in `tests/test_gates.py` enforce them.
**When a gate fails, fix the code. Never edit the gate to make it pass.**

## Every option is declared

- Every capability is an option in `src/kazmax/options/areas/`, with a stable
  id, an English and an Arabic title, and an anchor to its place in the code.
- An option is either **wired** (it works) or a **stub** (its class exists and
  raises `NotWired`).
- Wiring an option fills in a class that already exists. It never changes the
  core, the ports, the data model or the events.
- After changing options, run `scripts/gen_catalog.py --write`.

## The core rules

- **The organisation is explicit.** Every port and service method takes
  `ctx: Context` first, and a `Context` cannot exist without a tenant.
- **Everything is async.** Nothing blocks the event loop.
- **Outward actions go through the effect journal.** The stop-all switch is
  checked first. An unknown outcome is never retried blindly.
- **Outside text is data.** It reaches a model inside the data fence, and it
  is never stored as something the organisation or a member said.
- **There is one text normaliser:** `kazmax.core.text.fold`.
- **English and Arabic are equals,** in every title, message and page.
- **No secret leaves the vault.** It never appears in settings, logs, answers,
  URLs or child environments.
- **Each table carries `tenant_id`,** with row-level security enabled and
  forced. Only the tables listed as global are exempt.

## Third-party packages

- Only adapters (`kazmax.adapters.*`) import packages outside the standard
  library, and only inside the methods that need them, never at module top.
  The core, ports, services, options, API and UI never import them.
- A vendor SDK lives in exactly one adapter package, listed in
  `SDK_HOMES` in `src/kazmax/options/gates.py`. A new SDK gets its line
  there, in the same change.

## The X API client

KazmaX uses **X's official SDK, XDK** (`xdk` on PyPI, MIT, generated from X's
OpenAPI document), and only **behind `XApiPort`**, in the adapter
`kazmax.adapters.x.client_xdk` (option `x.api.client.xdk`).

- `xdk` is imported only inside `kazmax.adapters.x` (`SDK_HOMES`). No service,
  port or other adapter uses it directly; they all go through `XApiPort`.
- Before the XDK adapter is wired, check that the SDK lets it:
  1. turn off its own retries for every write (post, reply, delete, DM,
     follow, like and so on), because a write whose outcome is unknown is
     never retried;
  2. send through KazmaX's pinned HTTP transport, so the proxy, safe-fetch
     rules and secret masking still apply;
  3. see each response's status code and its `x-rate-limit-*` headers.
- **If all three hold,** the XDK adapter is the default client.
- **If not,** it serves reads, sign-in and streams only, and writes go
  through `kazmax.adapters.x.client_v2` (option `x.api.client.v2`).
- Either way, each call is checked against `operations.json` (X's own
  operation list), and a timeout after the request has left is an unknown
  outcome, never a retry.

## Commands

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe scripts\gen_catalog.py --write
```

Stage new files before you run the gates. The gates read the tree as it is on
disk.
