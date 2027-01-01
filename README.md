# KazSocial

An open-source framework and self-hosted product for an AI agent that reads and
replies on **X, WhatsApp, Instagram and Messenger**, with every outward message
going through human approval, a durable effect journal and a stop-all switch.
It is built for companies, government bodies and individuals.

**Status (31 Dec 2026):** the first usable version is built. `main` was closed
on 25 Dec 2026 with 5,439 tests passing on the author's PC (Helm chart tests
run with Helm 4.3.3); two post-close fixes are recorded in
[docs/first-run-open.md](docs/first-run-open.md). The platform adapters are
proven against their simulators and disposable Postgres, **not yet against live
X/Meta accounts**; the one whole security audit and the two outside proof
rounds are still pending before a real account is connected. Most of the
~2,852 declared options are intentional stubs for later platforms and features.
Start at [docs/09-progress.md](docs/09-progress.md).

> **Maintenance note.** This project is not maintained on a frequent schedule;
> changes and fixes may arrive when the maintainer has time or receives help from
> contributors, so response times and new features are best-effort. The clean
> first-install walkthrough in [docs/11-first-start.md](docs/11-first-start.md)
> (Docker Compose from an empty machine to one approved reply) is written but has
> **not yet been run end-to-end and verified**, so first-time setup may still have
> rough edges. The automated suite and Linux CI on `main` are green.

## What works today

- **One governed send path.** Drafts pass content checks, floors, caps, quiet
  hours and approval; every outward action goes through the effect journal with
  idempotency, a stop-all switch, one-send guarantees and honest unknown-outcome
  handling.
- **X through the official XDK** (pinned, retries off, behind `XApiPort`):
  posts, replies, direct messages and reads. The adapter is built; a live
  account has not been connected yet.
- **WhatsApp, Instagram and Messenger** through the official Cloud/Graph APIs,
  built the same way and likewise verified on simulators only.
- **A staff approval desk in Telegram** (cards, one-time linking codes, buttons
  and text commands, English and Arabic). The Discord and Slack packages in
  `examples/` are builder examples, not shipped desks; Microsoft Teams is not
  built.
- **A web staff app** for sign-in and recovery, approvals, inbox, accounts,
  models, knowledge, rules, members and roles, workspaces, settings, audit and
  privacy rights.
- **The agent** drafts with tools and always keeps a person in the loop;
  **memory** keeps per-person facts only with consent and supports access,
  export, erasure and legal holds; **knowledge** provides documents, approved
  answers and search; **moderation** checks incoming and outgoing text;
  **governor** provides approval policies, quiet hours, posting caps, crisis
  mode and ordered approval chains with escalation.
- **Self-hosting:** a Docker Compose stack (pgvector Postgres, one-shot
  `migrate`, `api`, `worker` and an `operator` CLI) and a Helm chart. Operator
  commands include `first-org`, `set-password`, `add-model`, `add-bot`,
  `add-x-app`, `add-account`, `check`, `worker` and `purge-organisation`.
- **English and Arabic are equals** in titles, messages, pages and the developer
  guide.

## Current limits (honest)

- No live platform call has been made; the audit and two proof rounds precede
  connecting a real account.
- 624 of 939 reserved API routes still answer `501` with their option id
  ([docs/13-routes-not-built.md](docs/13-routes-not-built.md)); these are
  later features (analytics, MCP administration, access reviews, campaigns,
  Ramadan quiet hours, whole-organisation export and more).
- File uploads need an object store and a malware scanner. A local-disk object
  store adapter exists, but the default Compose file does not enable it; S3/MinIO
  and multi-replica scheduler/dispatcher roles are later work. The worker runs
  the periodic jobs in a single deployment.
- The package version in `pyproject.toml` stays `0.0.0` on purpose while the
  kernel carries the real compatibility version; setting the release version
  and tagging `1.0.0` is a release-time step (one test pins the distinction).
- The full open list, including medium and low debts, is in
  [docs/09-progress.md](docs/09-progress.md) ("Known debts") and
  [docs/first-run-open.md](docs/first-run-open.md).

## Who it is for

| User | Typical use |
|---|---|
| Companies | Brand and customer-care accounts, several staff, review before posting |
| Government bodies | Official accounts, approval chains, record-keeping rules, data kept in the country |
| Individuals | One person, one account: the same framework with the smallest setup |

## Relation to Kazma

KazSocial is a separate project. It imports no Kazma package and shares no
runtime with it. [Kazma](https://github.com/Mubder/kazma) (MIT, same author)
is where its lessons, designs and some copied code come from. The
[from-Kazma document](docs/01-from-kazma.md) says exactly what is taken and
what is left behind.

## License

[MIT](LICENSE) — decided by the copyright holder when the repository became
public on 1 Jan 2027 (decision 2 in [docs/04-decisions.md](docs/04-decisions.md)
records the change from the earlier Apache-2.0 proposal).

## Documents

| Document | What it covers |
|---|---|
| [AGENTS.md](AGENTS.md) | The binding rules for every agent and contributor, including the X API client rule |
| [docs/09-progress.md](docs/09-progress.md) | Where the work is now, what is open, and where the next agent starts |
| [docs/first-run-open.md](docs/first-run-open.md) | What the first full test run found and what remains open |
| [docs/11-first-start.md](docs/11-first-start.md) | From an empty machine to the first approved reply (Compose) |
| [docs/13-routes-not-built.md](docs/13-routes-not-built.md) | The reserved API routes that answer 501 today |
| [docs/01-from-kazma.md](docs/01-from-kazma.md) | What to copy from Kazma, what to keep only as design, what to leave behind |
| [docs/02-new-requirements.md](docs/02-new-requirements.md) | What companies and governments need that Kazma does not have |
| [docs/03-lessons.md](docs/03-lessons.md) | The lessons that cost Kazma the most, so KazSocial starts with them |
| [docs/04-decisions.md](docs/04-decisions.md) | The recorded architectural and legal decisions |
| [docs/05-options-catalog.md](docs/05-options-catalog.md) | Every option, generated from the code: wired or stub |
| [docs/06-architecture.md](docs/06-architecture.md) | Layers, rules, wiring, the data model, events and main flows |
| [docs/07-conventions.md](docs/07-conventions.md) | How to write a port, an adapter, a service and an option |
| [docs/08-modules.md](docs/08-modules.md) | The module layout, contracts and the ordered build plan |
| [docs/10-developer-guide.md](docs/10-developer-guide.md) | Build a network or staff channel module, step by step ([العربية](docs/10-developer-guide.ar.md)) |

## Working on it

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -e ".[test,x,documents]" `
  -e examples/bluesky -e examples/discord -e examples/mastodon -e examples/slack
.venv\Scripts\python.exe -m pytest
```

For the full, isolated run the project uses before a release (each part gets
its own disposable Postgres; Docker required, `helm` on `PATH` for the chart
tests, `uv` on `PATH` for the isolated install parts):

```powershell
python scripts/run_tests.py --together 8
```

After changing options, regenerate the catalogue and the guide contracts:

```powershell
.venv\Scripts\python.exe scripts/gen_catalog.py --write
.venv\Scripts\python.exe scripts/gen_guide_contracts.py --write
```

The tests include the gates that hold the catalogue, the code, the schema and
the layering to each other. Each gate also runs on a deliberately broken
sample, so a gate that stops seeing problems fails too.
