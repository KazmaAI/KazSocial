# What KazSocial takes from Kazma

Kazma's copyright belongs to the same author, so code copied from it can be
published under KazSocial's own licence. Paths below are relative to the
[Kazma repository](https://github.com/Mubder/kazma) as of December 2026
(main at `f47f7e72e`). `core/` means `kazma-core/kazma_core/` and `gw/`
means `kazma-gateway/kazma_gateway/`.

## Why KazSocial does not import Kazma

Kazma's parts are not libraries. They are tied into the rest of Kazma:

| Kazma part | Size | Most-used imports from the rest of Kazma |
|---|---|---|
| Memory (`core/memory/`) | 103 files, ~66,400 lines | Spaces (110), data paths (91), database layer (84), Documents (62), settings store (50), safety (29) |
| X API (`core/x_api/`) | 52 modules, ~14,400 lines | settings store (28), Spaces (27), database layer (11), data paths (9) |

Memory was once its own package (`kazma-memory`), and it was folded into the
core on purpose. Using any of these parts means running all of Kazma. So
KazSocial copies code where the logic stands on its own, and rewrites the rest
from the design.

## 1. Copy the code (mature, mostly standalone logic)

### X API

| What | Kazma path |
|---|---|
| Official X API v2 client, OAuth 1.0a user context | `core/x_api/client.py`, `core/x_api/oauth1.py` |
| Sign in with X (OAuth 2.0 with PKCE), for the parts of the API that only accept OAuth 2.0 | `core/x_api/oauth2_sign_in.py` |
| Catalogue of X API operations | `core/x_api/x_api_operations.json` |
| X's weighted character count | `core/x_api/text_length.py` |
| Thread splitting and thread rules | `core/x_api/threads.py`, `core/x_api/thread_policy.py` |
| What the account's API plan allows (probe and entitlement) | `core/x_api/capabilities.py`, `core/x_api/entitlement.py` |
| Post log: quota counting and duplicate detection, never talks to X | `core/x_api/ledger.py` |
| Polling mentions and routing summons to replies | `core/x_api/mentions_fire.py` |
| Reply drafting, reading the conversation, reply style | `core/x_api/reply.py`, `core/x_api/conversation_pack.py`, `core/x_api/reply_style.py` |
| Stance: declared subjects and views, so the agent never invents an opinion | `core/x_api/stance.py` |
| Daily model-spend reservations per tenant | `core/x_api/ai_budget.py` |

### Chat adapters

| What | Kazma path |
|---|---|
| Telegram, Discord, Slack, WhatsApp: receive, parse, send, buttons and callbacks, voice to text | `gw/adapters/` (one set of `*_receive.py`, `*_parse.py`, `*_send.py`, `*_keyboards.py`, `*_callbacks.py`, `*_stt.py` per app) |
| Outbox: a send reports whether it was delivered | `gw/chat_outbox.py` |

### Arabic text

| What | Kazma path |
|---|---|
| Arabic spelling fold for search | `core/documents/arabic.py` (`fold_for_search`), `core/memory/word_search.py` (`fold`) |
| Matching a name in any of its forms without catching other words (the prefix trap, see lessons) | `core/memory/mention_match.py` |
| Arabic facts and verbs | `core/memory/arabic_facts.py`, `core/memory/arabic_verbs.py` |
| Kuwaiti dialect words | `core/arabic/kuwaiti_lexicon.py` |

### Security

| What | Kazma path |
|---|---|
| Fence that marks outside text as data before it reaches a model | `core/safety/prompt_fence.py` |
| Fetches pinned to a checked address (no SSRF) | `core/security/ssrf.py`, `core/security/ssrf_pin.py`, `core/security/pinned_request.py` |
| Hiding secrets by key name and by value; token shapes | `core/security/config_mask.py`, `core/security/provider_mask.py`, `core/security/token_shapes.py`, `core/security/secret_scan.py` |
| OpenAI-compatible model layer | `core/provider_adapters.py` |

## 2. Keep the design, rewrite the code

### Memory

The ideas are proven and measured. The storage is not worth copying.

| Idea | Kazma path to read |
|---|---|
| Fact extraction (a deep pass and a quick pass) | `core/memory/belief_extractor.py` |
| "Whose statement is this": a model's reading is never stored as the person's own words | `core/memory/own_words.py`, `core/memory/speakers.py` |
| Outside text (posts, pages, mail) is never a person's statement | `core/memory/outside_source.py` |
| Changes over time: a new fact replaces an old one, and the history is kept | `core/memory/changes.py` |
| Recall: evidence ranking, query words, dates and time words | `core/memory/recall.py`, `core/memory/query_terms.py`, `core/memory/time_words.py` |
| People and entities | `core/memory/entity_resolution.py` |
| Final forgetting, with a ledger every writer checks first | `core/memory/forget.py`, `core/memory/forget_journal.py` |

**Storage in KazSocial:** a single Postgres database with pgvector, and the
tenant in every row. Kazma keeps memory in SQLite and Chroma, with mirrors in
Postgres and Neo4j: many copies to keep in step, and every forget has to
reach all of them.

### Posting safety

| Idea | Kazma path to read |
|---|---|
| One service that writes to X, which knows which post it owns | `core/x_api/publication_service.py` |
| Approval registry: every approval path in one place, denied by default | `core/safety/hitl_gates.py` |
| Approval card for actions that cannot be undone | `core/x_api/irreversible_card.py` |
| Effect journal: a side effect with an unknown outcome is never retried, so nothing is posted twice | `core/agent/effect_journal.py` |
| Commitment layer for side effects | `core/safety/commitment/` |

### Engineering discipline

| Idea | Kazma path to read |
|---|---|
| A register of every data store, with its tenant rule and retention | `core/store_registry.py` |
| One catalogue of every alert | `core/observability/alert_catalog.py` |
| Tests that check every sibling of a fixed bug, read from the real source | `tests/test_static_gates.py` in Kazma |

## 3. Leave behind

- The Windows service guard and its reload machinery
- The IDE, the TUI and the documents pipeline
- The swarm engine and its autoscaler
- The installer, and the management of Kazma's own Docker engine
- Every assumption that one operator owns the whole install
- Fixes that only exist because of Kazma's history, such as migrations from older layouts
