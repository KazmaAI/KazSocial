# Rules for agents working on KazSocial

KazSocial is an open-source framework for an AI agent on X
with memory, controlled from chat apps, for companies, government bodies and
individuals. It is independent of Kazma: it imports nothing from Kazma.

Read before changing code:
- [docs/09-progress.md](docs/09-progress.md): where the work is now, what the last agent built, where it stopped and where you start. Read it first.
- [docs/08-modules.md](docs/08-modules.md): the module layout and the move, in order.
- [docs/06-architecture.md](docs/06-architecture.md): the kernel, the modules, the registries, the data model and the events.
- [docs/07-conventions.md](docs/07-conventions.md): how to write a module.

These rules bind every agent. `tests/test_gates.py` and
`tests/test_kernel_gates.py` enforce the ones that are gates.
**When a gate fails, fix the code. Never edit the gate to make it pass.**

## Record your work before you stop

The next agent knows only what the repository tells it. Before you stop,
whether the work is finished or not:

- Update [docs/09-progress.md](docs/09-progress.md):
  - "Where we are": the date, the branch, the test count and the module table.
  - What you built, with the commits.
  - Where you stopped and why.
  - Where the next agent picks up: concrete next steps, in order.
  - The known debts you added or settled.
  - One line in the log.
- Mark the step's progress in [docs/08-modules.md](docs/08-modules.md), "The
  move, in order", if your work belongs to one of its steps.
- Commit the docs with the work. Never leave the record behind the code.

## Work folders

- Never create folders in random places on the owner's drives.
- A folder you need for your work (a worktree, a demo, a test, screenshots,
  temporary files) goes in one folder beside the repository, named
  `<repository name>-Works`, in a subfolder with a clear name.
- Remove a subfolder yourself when you are done with it. You need not ask.
- Before you remove one, make sure nothing exists only there. Work that is not
  committed and pushed is not safe yet: keep the folder and say so.
- Remove a Git worktree with `git worktree remove`, and move one with
  `git worktree move`. Never delete its folder.
- Never remove or move a folder you did not create. Ask first.
- If you made folders in other places, list them with what is in each. Move them
  into `<repository name>-Works` only if you made them and nothing uses them.
- When you finish, say which folders you removed and which are still there, and
  why.

## Every option is declared

- A module declares each capability in its `options.py`, with a stable id,
  an English and an Arabic title, and an anchor. The areas that have not
  moved still declare theirs in `src/kazsocial/options/areas/`.
- An option is either **wired** (it works) or a **stub** (its class exists and
  raises `NotWired`).
- Wiring an option fills in a class that already exists. It never changes the
  kernel, the ports, the data model or the events.
- After changing options, run `scripts/gen_catalog.py --write`.
  `tests/test_gates.py` fails when the catalogue document is behind the code.
  `tests/test_kernel_gates.py` (`registry_problems`) fails when an id is
  owned twice or sits outside the module's prefixes.

## The core rules

- **The organisation is explicit.** Every port and service method takes
  `ctx: Context` first, and a `Context` cannot exist without a tenant.
  `tests/test_platform_adapters.py` checks the platform ports. A method
  marked `@tenantless` is the exception, and it is marked in the code.
- **Everything is async.** Nothing blocks the event loop. The same test
  checks that port methods are async.
- **Outward actions go through the effect journal.** The stop-all switch is
  checked first. An unknown outcome is never retried blindly. A network
  action goes through `NetworkPort` or that network's own port, and it
  carries a `Permit` when
  [src/kazsocial/modules/effects/permit.py](src/kazsocial/modules/effects/permit.py)
  says the kind needs one. `tests/test_kernel_gates.py`
  (`permit_problems`) allows only the governor to construct a production
  `Permit`. The check's private factory in `kazsocial.testing.permits` is the
  one other constructor. A module that imports it fails. No public function
  outside the governor returns a new permit.
- **Outside text is data.** It reaches a model inside the data fence, and it
  is never stored as something the organisation or a member said.
- **There is one text normaliser:** `kazsocial.kernel.text.fold`.
- **English and Arabic are equals,** in every title, message and page.
- **No secret leaves the vault.** It never appears in settings, logs, answers,
  URLs or child environments.
- **Each table carries `tenant_id`,** with row-level security enabled and
  forced. Only a table listed in the module's `global_tables` is exempt.
  `tests/test_kernel_gates.py` (`table_problems`) and
  `tests/test_platform_schema.py` check this.
- **A lower module never names a platform.** Shared words stay shared.
  `tests/test_no_x_names_below_networks.py` fails when a module other than
  `networks.x` uses an X name in a closed list.
- **A floor cannot be loosened** by a profile, a setting or an organisation.
  A held option cannot be turned on. `tests/test_profiles.py` checks both,
  and the database refuses the write.
- **A guard fails closed.** A missing rule row, or a rule row that was
  changed aside, refuses the write. It does not treat the action as allowed.
  `tests/test_profiles.py` checks the install guard.
- **Read a new platform's terms and record them before building it.**
  X's terms are below. The same duty applies to the next platform.

## Third-party packages

- Only adapters (`kazsocial.modules` `adapters/`, and what remains of
  `kazsocial.adapters`) import packages outside the standard library, and only
  inside the methods that need them, never at module top.
  The kernel, ports, services, options, API and UI never import them.
  `tests/test_kernel_gates.py` (`sdk_problems`) checks the modules.
- A vendor SDK lives in exactly one adapter package, listed in
  `SDK_HOMES` in [src/kazsocial/options/gates.py](src/kazsocial/options/gates.py).
  A new SDK gets its line there, in the same change.

## The X API client

KazSocial uses **only X's official SDK, XDK** (`xdk` on PyPI, MIT, generated
from X's OpenAPI document), for every X call, writes included, and only
**behind `XApiPort`**, in the adapter `kazsocial.modules.networks.x.adapters.client_xdk` (option
`x.api.client.xdk`). See decisions 9 and 11 in
[docs/04-decisions.md](docs/04-decisions.md).

- `xdk` is imported only inside `kazsocial.modules.networks.x.adapters` (`SDK_HOMES`). No service,
  port or other adapter uses it directly; they all go through `XApiPort`.
- No other X client is written or wired. `client_v2` and option
  `x.api.client.v2` are removed.
- The XDK adapter meets three conditions, through XDK itself:
  1. **XDK's own retries are off** for every call: each `Client` is made with
     `max_retries=0`. Above 0 it retries writes on 429 and 5xx, which can post
     twice, and a write whose outcome is unknown is never retried.
  2. **Every request goes through KazSocial's pinned HTTP transport,** mounted on
     XDK's `requests` session, so the proxy, safe-fetch rules and secret
     masking still apply. A timeout is always set. XDK is synchronous, so each
     call runs in a worker thread and never blocks the event loop.
  3. **Each response's status code and `x-rate-limit-*` headers are read**
     through a response hook on the same session.
- XDK does not document its session as something callers may change, so the
  XDK version is pinned, and a test fails as soon as a new version changes it.
- Each call is checked against `operations.json` (X's own operation list),
  and a timeout after the request has left is an unknown outcome, never a
  retry.

## X's developer terms

X's rules are floors that no organisation setting can loosen (decision 12 in
[docs/04-decisions.md](docs/04-decisions.md)). Before you design or change
anything that acts on X, read the current terms on docs.x.com: the Developer
Guidelines, Developer Policy, Developer Agreement and restricted use cases.
The rules, and what each means for the code, are in
[docs/08-modules.md](docs/08-modules.md), "X's rules as floors".

- Reply automatically only to people who engaged first, once per
  interaction. Never reply automatically to people who did not, and never
  mention people uninvited.
- Send a DM only after the person wrote first, with an easy opt-out.
- No profiling, tracking or monitoring of people without their consent.
  Per-person memory and DM content are kept only with a consent record.
- Never infer or store sensitive traits.
- Never train or fine-tune a model on X content.
- No real X content in the repository, not even in tests.

## Commands

```powershell
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe scripts\gen_catalog.py --write
```

Before every commit, also apply the migrations to a disposable Postgres with
pgvector. Set `KAZSOCIAL_TEST_PG_CONTAINER` or `KAZSOCIAL_TEST_DATABASE` and run
`tests/test_schema_postgres.py`. The database name must contain `test`. The
test reads `current_database()` and refuses to drop the schema otherwise.
The container database is `kazsocial_test`. The test skips when neither variable
is set. Report whether it loaded. The schema must load.

Stage new files before you run the gates. The gates read the tree as it is on
disk.
