# Agent core — 25 Dec 2026

Branch `agent-core`, with `round9` merged. The agent turns one request into a
draft. It does not send.

## What was built

First version:

- Postgres records (`agent.records.postgres`) and prompt versions
  (`agent.prompts.postgres`). Migration `0004_run_contract.sql` widens run
  statuses and step kinds and keeps the older words.
- `OwnLoopEngine` (`agent.engine.own`) and dialect by the classification route
  (`agent.dialect.model`). The other engines and dialect adapters stay stubs.

Second version (the checked turn):

- A run reads the organisation's voice and stances
  (`BehaviourService.profile_for`) and its forbidden and careful subjects,
  chooses the reply language and Arabic register, searches knowledge, recalls
  memory with consent, drafts, checks the claims, has the reviewer look (one
  revision at most), and runs the content checks on the final text.
- A part that is missing or fails makes the draft need a person. The reasons
  are fixed words in English and Arabic (`services/reasons.py`).
- Four tools are wired: `tool.knowledge_search`, `tool.memory_recall`,
  `tool.read`, `tool.escalate`.

## What holds

- Outside text is fenced. So are knowledge hits, memory and tool results. The
  origin in a fence header cannot end the line or the fence.
- Characters that hide or reorder text are removed. Joiners, direction marks
  and emoji flags stay.
- Injection findings go to the reviewer and mark the draft.
- The message, the system text and the rules are never dropped to fit. A long
  message is shortened inside its fence and the draft says so.
- A restricted knowledge hit never reaches the model. An internal one is
  labelled, and a draft that repeats six of its words in a row needs a person.
- A claim is supported only by a clear yes from a model that names the hit, and
  numbers, days, months and names found in that hit.
- A tool with no policy is denied. An approval counts for one call with one set
  of arguments, once. Every call of the model is answered under its own id.
- A built-in tool gets the account, person and conversation from the run, never
  from the model.
- An MCP tool acts outward and is a danger until a policy says otherwise. It
  cannot take a built-in tool's name. Only its own organisation sees it.
- Every run ends with a recorded reason. Drafting raises `CouldNotTell` when the
  model did not answer and `PolicyRefused` when it was refused.
- Waiting runs are bounded (256, one hour). An evicted run ends `expired`.
- The plain path and the engines mark their drafts as needing a person.

## Choices

- `DraftingService` calls the runtime with `may_wait=False`: nobody there
  resumes a run, so a tool that needs approval is skipped and the draft is
  marked.
- A careful subject or a declined stance in the message marks the draft.
- `tool.escalate` only marks the run. It raises no escalation record.
- Without a token counter the cost of text is its UTF-8 bytes divided by three.

## Still open

- **`flows` does not read `needs_human`.** `modules/flows/services/loop.py`
  uses the draft's text and language only, so on an automatic flow a draft that
  needs a person is sent if the governor allows it. The owner of `flows` must
  make it ask a person, and keep `escalation_reason` as the version's note.
- `flows` passes no `person_id` and no `conversation_id`, so memory and the
  conversation tool have nothing to read.
- The composition still builds the plain path (`DraftingService(None, models)`).
- `AgentRequest.conversation_id` is a string. `read_conversation` needs this
  product's own conversation id.
- `agent.dialect.gulf_lexicon`, `agent.dialect.camel_tools`, the file and
  Langfuse prompt registries, the five framework engines, `DataFence.fence_all`.
- `find_runs` does not apply `cursor`. Prompt outcomes do not count approved,
  edited or rejected drafts.
- A waiting tool call is continued only in the same process.
- The name check sees Latin capitals and the names the judging model lists. It
  cannot see an Arabic name the model leaves out.
- No test was run, no Postgres load, no call to a model or a platform.
