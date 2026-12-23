# KazmaX (temporary name)

An open-source framework for running an AI agent on X with memory, controlled
from chat apps. It is built for companies, government bodies and individuals.

**Status:** day-0 skeleton. Every option is declared and has its place in the
code; most are stubs that raise `NotWired` until they are wired. The name is
a placeholder.

## What it does

- **Works on X through the official X API.** It reads mentions, drafts replies
  and posts, writes threads and schedules posts.
- **Remembers the people it talks to on X** and what they said, per
  organisation and per X account. The rules for what it keeps are written down
  and can be inspected.
- **Is controlled from chat apps:** Telegram, Discord, Slack, WhatsApp and
  Microsoft Teams. A draft arrives in a chat, a person with the right role
  approves it, and only then does the agent publish.
- **Runs on your own servers.** It needs no outside service except X itself,
  and works with any OpenAI-compatible model, including local ones.
- **Treats English and Arabic as equals.** Everything that reads or answers in
  a language is built and tested in both.

## Who it is for

| User | Typical use |
|---|---|
| Companies | Brand and customer-care accounts, several staff, review before posting |
| Government bodies | Official accounts, approval chains, record-keeping rules, data kept in the country |
| Individuals | One person, one account: the same framework with the smallest setup |

## Relation to Kazma

KazmaX is a separate project. It imports no Kazma package and shares no
runtime with it. [Kazma](https://github.com/Mubder/kazma) (MIT, same author)
is where its lessons, designs and some copied code come from. The
[from-Kazma document](docs/01-from-kazma.md) says exactly what is taken and
what is left behind.

## Documents

| Document | What it covers |
|---|---|
| [AGENTS.md](AGENTS.md) | The binding rules for every agent and contributor, including the X API client rule |
| [docs/01-from-kazma.md](docs/01-from-kazma.md) | What to copy from Kazma, what to keep only as design, what to leave behind |
| [docs/02-new-requirements.md](docs/02-new-requirements.md) | What companies and governments need that Kazma does not have |
| [docs/03-lessons.md](docs/03-lessons.md) | The lessons that cost Kazma the most, so KazmaX starts with them |
| [docs/04-decisions.md](docs/04-decisions.md) | Decisions to make before the first line of code |
| [docs/05-options-catalog.md](docs/05-options-catalog.md) | Every option, generated from the code: wired or stub |
| [docs/06-architecture.md](docs/06-architecture.md) | Layers, rules, wiring, the data model, events and main flows |
| [docs/07-conventions.md](docs/07-conventions.md) | How to write a port, an adapter, a service and an option |
| [docs/08-modules.md](docs/08-modules.md) | Proposal: a small kernel and one module per capability, with X as the first network module |
| [docs/09-progress.md](docs/09-progress.md) | Where the work is now and where the next agent starts |
| [docs/10-developer-guide.md](docs/10-developer-guide.md) | Build a network or staff channel module, step by step ([العربية](docs/10-developer-guide.ar.md)) |

## Working on it

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe "pytest>=8"
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe scripts\gen_catalog.py --write
```

The tests include the gates that hold the catalogue, the code, the schema and
the layering to each other. Each gate also runs on a deliberately broken
sample, so a gate that stops seeing problems fails too.
