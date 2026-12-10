# KazmaX (temporary name)

An open-source framework for running an AI agent on X with memory, controlled
from chat apps. It is built for companies, government bodies and individuals.

**Status:** design stage. There is no code yet, and the name is a placeholder.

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
| [docs/01-from-kazma.md](docs/01-from-kazma.md) | What to copy from Kazma, what to keep only as design, what to leave behind |
| [docs/02-new-requirements.md](docs/02-new-requirements.md) | What companies and governments need that Kazma does not have |
| [docs/03-lessons.md](docs/03-lessons.md) | The lessons that cost Kazma the most, so KazmaX starts with them |
| [docs/04-decisions.md](docs/04-decisions.md) | Decisions to make before the first line of code |
