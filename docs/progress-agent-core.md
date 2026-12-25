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

## The mark reaches the send (flows)

- `conv_draft_versions.needs_person` and `person_reason` are written with the
  version (conversations `0058`). The mark is never taken off a row.
- The governor reads it from the stored row at the decision and at every
  recheck. Only a person's vote for exactly that version lets it leave. A
  version that cannot be read permits nothing and ends nothing.
- `kazsocial_send_stopped` asks it too (flows `0021`, governor `0036`).
- The card and the web's approval page show the reason in the reader's language.
- A version a member wrote, and a template draft, carry no mark.
- `flows` gives the agent the person, this product's conversation id, the
  account's workspace and up to six earlier messages with the replies sent.
- No draft: a refusal is told to a person at once. A failed read, a silent
  model or a fault is tried again after longer waits, and after a day it is
  refused and a person is told (`flows.agent`). The day is counted from the
  same record as quiet hours use, so the two waits share one bound.

**Until the composition passes the runtime, every draft is marked,** so every
automatic flow asks a person. That is the plain path: it checks nothing.

## What the composition must pass

Today: `_DraftsWhileActive.__init__` calls `DraftingService(None, models)`. It
must call `super().__init__(runtime, models)`.

`AgentRuntime(records, models, tools, prompts, window, limits, ...)`:

| Argument | What |
| --- | --- |
| `records` | `PostgresAgentRecords({"database": database})` |
| `models` | the chat model |
| `tools` | `ToolRegistry(policies, records, tools, mcp, effects=, governor=, approvals=)` |
| `prompts` | `PromptService(PostgresPromptRegistry({"database": database}), records)` or None |
| `window` | `ContextWindow(models)` |
| `limits` | `TurnLimiter()` |
| `fence` | `DataFence()` |
| `screen` | `InjectionScreen(detectors)` |
| `language` | the models module's language detector |
| `grounding` | `GroundingChecker(models, knowledge)` |
| `reviewer` | `ReviewerAgent(models)` |
| `moderation` | the moderation service that checks a final text |
| `behaviour` | `BehaviourService` |
| `subjects` | the governor's subject policy store |
| `memory`, `consent` | the memory recall and consent services |
| `knowledge` | the knowledge search service |

An argument that is missing does not stop a run: the draft is marked for a
person and the card says why.

`tools` maps names to built-in tools, each with its config:

| Tool name | Class | config |
| --- | --- | --- |
| `search_knowledge` | `KnowledgeSearchTool` | `search` |
| `recall_person` | `MemoryRecallTool` | `recall`, `consent` |
| `read_conversation` | `ReadConversationTool` | `store` (conversations) |
| `hand_to_person` | `EscalateTool` | none |

### The first tool policies

A tool with no policy is denied. Applying a profile must write these three rows
in `tool_policies` for the organisation, with no default in code:

| tool | tier | decision |
| --- | --- | --- |
| `search_knowledge` | `safe` | `allow` |
| `recall_person` | `safe` | `allow` |
| `read_conversation` | `safe` | `allow` |

Nothing writes them yet, and `governor.tool_policies.postgres` is a stub: every
method raises `NotWired`. With that stub the runtime offers no tools and marks
every draft. The store's read and the profile's three rows are needed before an
automatic flow can send without a person.

## Still open

- `AgentRequest.history` is put with the memory in the model's context, so it is
  left out first when space runs out, and a draft that lost it is marked.
- `answer_member` is not asked for by `channels`, so nothing was added for it.
- A draft the organisation schedules is not sent by anything yet
  (`DraftService` is a stub). A new way to send must go through the governor.
- `agent.dialect.gulf_lexicon`, `agent.dialect.camel_tools`, the file and
  Langfuse prompt registries, the five framework engines, `DataFence.fence_all`.
- `find_runs` does not apply `cursor`. Prompt outcomes do not count approved,
  edited or rejected drafts.
- A waiting tool call is continued only in the same process.
- The name check sees Latin capitals and the names the judging model lists. It
  cannot see an Arabic name the model leaves out.
- No test was run, no Postgres load, no call to a model or a platform.
