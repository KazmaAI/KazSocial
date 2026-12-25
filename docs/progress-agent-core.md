# Agent core — 25 Dec 2026

Branch `agent-core`. The agent turns one request into a draft. It does not send.

## What was built

- Postgres records (`agent.records.postgres`) and prompt versions (`agent.prompts.postgres`).
  Migration `0004_run_contract.sql` widens run statuses and step kinds so the
  port's words fit, and keeps the older words (`succeeded`, `timed_out`,
  `retrieval`, `approval`, `decision`, `note`). A missing `draft_kind` is read
  back as a reply. `timed_out` with no limit kind is read as a time limit.
- The services that were still unwired: context window, drafting, grounding,
  injection screening, language, limits, prompts, review, the runtime, and tools.
  `fence_all` has no option and still raises `NotWired`.
- `OwnLoopEngine` (`agent.engine.own`): a plain loop over the model port.
  LangGraph, OpenAI Agents, Pydantic AI, Semantic Kernel and Google ADK stay stubs.
- Dialect by the classification route (`agent.dialect.model`), with an empty
  model name. The Gulf lexicon and CAMeL Tools stay stubs.
- File prompts and Langfuse stay stubs.

## What holds

- Outside text is fenced before a model sees it. It is not an instruction, not
  a tool's permission, and not something the organisation said. Fence markers
  inside the text are neutralised. Hidden and direction-override characters
  are stripped.
- The model name on every call from this module is empty. The route chooses.
- A tool with no policy is denied. A danger tool always asks. Arguments are
  not read when deciding. An account denial beats a tenant allow.
- A tool that acts outward runs only through the effect journal, after the
  governor's permit. The agent does not construct a permit. An unknown outcome
  is remembered and not tried again. Without a journal or a governor, the tool
  is not called.
- Time, input tokens, output tokens, cost and tool calls are checked in that
  order. The defaults are the floor; a request can only tighten them. There is
  no per-tenant limits table. The runtime also stops at `max_steps`. A stop
  records the limit and returns no draft.
- A cancelled run stays cancelled. A run left waiting in another process ends
  failed (`interrupted`): the request is not stored, because it would keep a
  person's words, so it is not continued. Nothing is sent either way.
- Per-person memory is read only when the caller supplies a consent reader and
  it grants this person. This module does not import privacy. No memory is written.
  Sensitive traits are not inferred or stored. Step summaries are fixed phrases.
  Tool arguments are masked for secret keys, and the tool's text is not stored.
- Arabic and English are equal reply languages. A dialect read below confidence
  0.5 is answered in Modern Standard Arabic.
- A claim is supported only when its folded text sits inside a knowledge hit.
  Anything else is marked unsupported. A review that is not JSON is handed to a person.
- The context budget is 8192 tokens minus the reserved output, because the chat
  port does not report a window. A fence is dropped whole or kept whole.
- Prompt version text is inserted, never updated. An experiment is stable for
  one conversation. Approval counts stay zero: the agent tables do not store
  the person's decision.
- `tests/test_platform_catalogues.py` lists the four newly wired adapters.
- `docs/05-options-catalog.md` was regenerated.

## Still open

- `agent.dialect.gulf_lexicon`, `agent.dialect.camel_tools`, the file and
  Langfuse prompt registries, and the five framework engines.
- `DataFence.fence_all` (no option of its own).
- `find_runs` does not apply `cursor`.
- Prompt outcomes do not count approved, edited or rejected drafts.
- A waiting tool call is continued only in the same process. A crash ends failed.
- The effect intent is a local value with the journal's fields. This module
  does not require `effects` or `privacy`, so it does not import them.
- No pytest run, no Postgres load, no call to a model or a platform. The
  schema test was not run. Trace the tests in `tests/test_agent_core.py` by
  hand before relying on them.
