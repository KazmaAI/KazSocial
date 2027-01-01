# Decisions to make before the first line of code

Each decision has a proposal and a status. The status changes to
**Decided**, with the date, once the owner agrees.

| # | Decision | Proposal | Status |
|---|---|---|---|
| 1 | Name | KazSocial | **Decided**, 24 Dec 2026 |
| 2 | Licence | MIT | **Decided by the owner**, 1 Jan 2027 (the earlier Apache-2.0 proposal is superseded) |
| 3 | Language | Python | Proposed |
| 4 | Storage | Postgres with pgvector, one store | Proposed |
| 5 | Tenancy model | Organisation → Workspace → X account, with row-level security | Proposed |
| 6 | Audience memory rules | Keyed by X user ID, deletions follow X, no sensitive inference | Proposed; read X's terms first |
| 7 | First control channels | Telegram and Teams first, then Slack, Discord, WhatsApp | Open |
| 8 | X API plan | Show each organisation what its plan allows and its quota use | Proposed |
| 9 | X API client | X's official SDK (XDK) behind `XApiPort` only; writes go through it only if it can turn off retries, use KazSocial's transport and show response headers | **Decided**, 10 Dec 2026; its fallback for writes is replaced by decision 11 |
| 10 | Modules | A small kernel and one package per capability; X becomes the first network module ([docs/08-modules.md](08-modules.md)) | **Decided**, 11 Dec 2026 |
| 11 | Official XDK only | XDK for every X call, writes included; the hand-written fallback `x.api.client.v2` is removed | **Decided**, 11 Dec 2026 |
| 12 | X's developer terms as floors | X's rules on replies, DMs, consent, deletion, AI training and government use become limits no setting can loosen | **Decided**, 11 Dec 2026 |
| 13 | Webhook addresses | One address serves one organisation and one platform; one organisation holds a platform account at a time | **Decided**, 25 Dec 2026 |
| 14 | Withdrawn consent | The connection is closed for good and erased; connecting again makes a new record | **Decided**, 25 Dec 2026 |
| 15 | Module mistakes | The core stops them while it runs; what the module check misses counts only when the core does not stop it | **Decided**, 25 Dec 2026 |
| 16 | One question, one note, one lock | Everything that can stop a send is read in one step; what a platform withdrew is written first; one lock per platform account | **Decided**, 25 Dec 2026 |

## 1. Name (decided 24 Dec 2026)

The name is **KazSocial**. KazmaX was a placeholder. The Python package is
`kazsocial`, settings start with `KAZSOCIAL_`, database functions with
`kazsocial_`, and outside modules register under `kazsocial.modules`. The
rename is one commit, made after the fifth round's repairs were merged. The
rename is done: the code and these documents say KazSocial.

## 2. Licence: MIT (decided by the owner, 1 Jan 2027)

The repository is released under the **MIT licence**; the text is in
[`LICENSE`](../LICENSE). This supersedes the earlier Apache-2.0 proposal. The
owner chose MIT to match Kazma, which uses MIT, at the moment the repository
became public. Code copied from Kazma is under the same copyright holder, so
the move is clean. The Apache-2.0 proposal's explicit patent grant was
considered for company and government legal teams, but the owner's final
choice is MIT.

## 3. Language: Python

The Kazma pieces copy across directly, and Python has the strongest tooling
for models.

**Where the staff screens live (decided by the owner, 25 Dec 2026).** Inside
KazSocial, which serves them itself: one program to install. They are plain HTML,
CSS and JavaScript over the `/v1` API, with no build step and no outside server.
They are not a separate web app.

**How the admin UI looks (decided by the owner, 24 Dec 2026).** It uses
Kazma's house theme, with its own copy of the values: nothing is imported from
Kazma.

- Faces: IBM Plex Sans Arabic for all text, in both languages, and IBM Plex
  Mono for code. Both ship with the UI under the Open Font License. No font
  comes from an outside server.
- Dark: page `#080d18`, card `#101a2e`, inset `#060a14`, line `#1e2d4a`, text
  `#eef3fb`, accent `#3b82f6`.
- Light: page `#f4f7fd`, card `#ffffff`, inset `#ecf1f9`, line `#dde5f0`, text
  `#0c1526`, accent `#2563eb`.
- Shape: cards have a 14px radius and a soft shadow, buttons and menu items 6px.
- A person's message runs in the direction of its own language, inside a page
  of either language.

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

## 9. X API client: XDK behind the port (decided 10 Dec 2026)

X publishes official SDKs, XDK (`xdk` on PyPI, MIT), generated from the same
OpenAPI document as KazSocial's `operations.json`. KazSocial uses XDK inside the X
adapter only (`x.api.client.xdk`). The core, services and ports never touch
it. The conditions are in [AGENTS.md](../AGENTS.md), "The X API client", and
a gate keeps `xdk` inside `kazsocial.modules.networks.x.adapters`. The fallback for writes that
this decision allowed was replaced by decision 11 on 11 Dec 2026.

## 8. X API plan and cost

The official X API is paid, and the plan decides what the agent can read.
The framework shows each organisation what its plan allows and how much of
its quota is used, and it degrades clearly when a feature is not in the plan.

## 10. Modules (decided 11 Dec 2026)

The code is reorganised by module instead of by layer, before anything is
wired. A small kernel holds the core types, the module contract
and the registries; every capability (memory, governor, X and so on) is a
module that brings its own ports, services, adapters, tables, options,
events, permissions, settings, routes and pages. Built-in modules and
plugins follow the same contract, so a new network such as Instagram is one
more module, not an edit to the core. The full proposal, its gates and the
order of the move are in [docs/08-modules.md](08-modules.md). As the code
moves, it replaces parts of [docs/06-architecture.md](06-architecture.md),
and [AGENTS.md](../AGENTS.md) and [docs/07-conventions.md](07-conventions.md)
are rewritten to match.

## 11. Official XDK only (decided 11 Dec 2026)

The owner's rule (11 Dec 2026): use only X's official SDKs. XDK 0.15.1 meets
the first of decision 9's three conditions (its retries are off by
default), and not, as documented, the other two: it accepts no transport of
the caller's own, and it returns no status or rate-limit headers on
success. KazSocial keeps XDK for every call, writes included, and meets the
two conditions through XDK's own `requests` session (a mounted transport and
a response hook), with the XDK version pinned and a test that fails when
that session changes. This removes the fallback to `x.api.client.v2` that
decision 9 allows. Details are in
[docs/08-modules.md](08-modules.md), "Official XDK only".

## 12. X's developer terms as floors (decided 11 Dec 2026)

X's Developer Guidelines, Developer Policy, Developer Agreement and
restricted use cases were read on docs.x.com on 11 Dec 2026. Their rules
become floors in the X module that no organisation setting can loosen:
automatic replies only to people who engaged first, DMs only after the person
wrote first, consent before keeping per-person memory or DM content, no
inferred sensitive traits, deletions within X's time limits, no training on
X content, and the Enterprise tier for government use. The rules, what each
means for the code, and the questions to ask X in writing are in
[docs/08-modules.md](08-modules.md), "X's rules as floors" and "Open
questions". This also covers the reading that decision 6 asks for.

## 13. Webhook addresses (decided 25 Dec 2026)

One webhook address serves one organisation and one platform, with as many of
that organisation's accounts as it likes. Where a platform does not say which
account a message is for, each account has an address of its own. One
organisation of an installation holds a platform account at a time. Sharing an
address between organisations needed the core to guess whose a message was, and
two repairs of the guessing failed.

## 14. Withdrawn consent (decided 25 Dec 2026)

A connection whose consent was withdrawn is closed for good and erased.
Connecting the account again makes a new record without the old history.
Requests to stop and the note of what was already answered carry over. Renewing
an expired sign-in keeps the record and loses nothing.

## 15. Module mistakes and the finish line (decided 25 Dec 2026)

A check that runs once cannot prove how a module behaves later. So the core
itself stops the serious mistakes while a module runs: sending twice, sending
after its permission ended, going on after a send with no answer. From the tenth
proof round, a mistake the module check misses restarts the count only when the
core does not stop it either, or when the guide wrongly says the check finds
it. A person other than the author reviews each module. Before modules from
strangers are accepted, each module needs its own locked process, which does
not exist yet.

Nothing is installed anywhere, so until the first installation a change to the
database need not repair rows written by an older version.

## 16. One question, one note, one lock (decided 25 Dec 2026)

Repairs that checked or recorded one thing in several steps kept leaving gaps
between the steps. Three rules replace them:

- **One final question.** Everything that can stop a send is read in one
  database statement, just before the request leaves
  (`kazsocial_send_stopped`). A very small gap between the answer and the
  bytes leaving always remains.
- **One permanent note.** When a platform answers that consent was withdrawn or
  a message is gone, that is written first, in a transaction of its own
  (`conv_platform_notes`). It stops sending from its commit, and stays.
- **One lock per platform account.** Every connection of one platform account
  takes the same lock (`kazsocial_hold_ids`).
