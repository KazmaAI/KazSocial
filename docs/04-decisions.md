# Decisions to make before the first line of code

Each decision has a proposal and a status. The status changes to
**Decided**, with the date, once the owner agrees.

| # | Decision | Proposal | Status |
|---|---|---|---|
| 1 | Name | KazmaX is a placeholder | Open |
| 2 | Licence | Apache-2.0 | Proposed |
| 3 | Language | Python | Proposed |
| 4 | Storage | Postgres with pgvector, one store | Proposed |
| 5 | Tenancy model | Organisation → Workspace → X account, with row-level security | Proposed |
| 6 | Audience memory rules | Keyed by X user ID, deletions follow X, no sensitive inference | Proposed; read X's terms first |
| 7 | First control channels | Telegram and Teams first, then Slack, Discord, WhatsApp | Open |
| 8 | X API plan | Show each organisation what its plan allows and its quota use | Proposed |

## 1. Name

KazmaX is temporary. The final name should work in English and Arabic, and
should be free on GitHub and PyPI and as a domain.

## 2. Licence: Apache-2.0

It includes an explicit patent grant, which the legal teams of companies and
government bodies look for. Kazma uses MIT. Code copied from Kazma can move
to Apache-2.0 because the copyright holder is the same.

## 3. Language: Python

The Kazma pieces copy across directly, and Python has the strongest tooling
for models. The admin UI can be a separate web app.

## 4. Storage: one Postgres with pgvector

One store for data, search and vectors, with the tenant in every row. It
avoids the mirrors that Kazma has to keep in step, and every forget and
retention rule acts in one place.

## 5. Tenancy model

See [docs/02-new-requirements.md](02-new-requirements.md), section 1.

## 6. Audience memory rules

See [docs/02-new-requirements.md](02-new-requirements.md), section 4. X's
Developer Agreement and Policy and its automation rules must be read before
this is decided.

## 7. First control channels

Proposal: Telegram, because its adapter copies across from Kazma, and Teams,
because companies and ministries use it. Slack, Discord and WhatsApp follow.

## 8. X API plan and cost

The official X API is paid, and the plan decides what the agent can read.
The framework shows each organisation what its plan allows and how much of
its quota is used, and it degrades clearly when a feature is not in the plan.
