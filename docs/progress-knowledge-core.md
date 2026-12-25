# Knowledge core (branch `knowledge-core`)

Nothing here has been run: no test, no database. `tests/test_knowledge_core.py`
(22 tests) and `tests/test_knowledge_documents.py` (21) are written and collect.
The migrations were not applied. No parser was given a file.

## Built

- `knowledge.store.postgres`: every method of the store, the index and the
  erasure port. Migration `0002_answer_drafts.sql` lets a draft answer have no
  approver, and requires one for an approved answer.
- Parsers: plain text, Markdown, HTML, CSV and JSON on the standard library;
  PDF (pypdf) and Word (python-docx) in the optional group `documents`.
- Services: collections, approved answers, ingestion, expiry, version compare
  and restore, search, rerank, citations, fenced context, and removal of the
  files of deleted documents.
- `knowledge/0003` and `models/0002`: a deleted workspace takes its collections,
  approved answers, model routes and model budgets with it.
- `security.read_url.pinned`: one page's visible text through the pinned client,
  public https addresses only, each redirect checked and followed by the reader.
- `objects.scan.clamav`: clamd's INSTREAM. The connection is handed in; security's
  `open_local_stream` dials loopback and private addresses only, so that storage
  opens no socket.
- Search passes no language filter, so a question finds knowledge in either
  language. An internal hit has no quote, and its fence origin ends
  `:internal:do-not-quote`. The agent's `search(...)` is `KnowledgeSearch.search`.

## Packages (checked on PyPI, 2026-12-25)

| Package | Version | Licence | Upkeep |
| --- | --- | --- | --- |
| pypdf | 7.4.2 (2026-12-19) | BSD-3-Clause | stable, four releases in December 2026 |
| python-docx | 1.2.0 (2025-06-16) | MIT | stable, slower: 1.1.x in 2023 and 2024 |
| lxml (needed by python-docx) | 6.2.1 (2026-11-29) | BSD-3-Clause | active |

## What holds

- A context bound to a workspace reads its workspace and what is tenant-wide,
  and writes its own workspace only. With no workspace it manages everything,
  and its search reads what is tenant-wide only.
- Search reads only the current version of an indexed document in a collection
  that is not archived. Old versions keep their chunks and vectors, for restore.
- Restricted collections, and collections naming their own embedding model, are
  indexed by words only. Meaning search compares the vectors of the model written
  last with the question's size.
- Words search handles the Arabic article and its common prefixes, and an
  English final "s". There is no other stemming.
- A file not scanned clean is never opened. Only clamd's exact `OK` is clean; a
  file over 100 MB, or a clamd that does not answer, is an error.
- PDF and Word: 20 MB, 60 seconds, 3,000,000 characters; PDF 1,000 pages and
  20 MB for one unpacked stream; Word 2,000 parts, 100 MB unpacked (20 MB of
  XML), counted while unpacking. A Word part with a document type or a zero byte,
  a part packed any other way than deflate, and a locked file are refused. Links,
  field codes, macros and embedded files are not followed or read.
- A PDF with no text comes back with `needs_ocr`, and ingestion says `no_text`.
- Pages: 5 MB, 20 seconds a request, five redirects.

## Still open

- Stubs: PPTX, XLSX and the other parsers; OCR; connectors; sitemap; sync; owner
  reminders; retention with legal holds; answers from approved replies.
- Nothing builds these services yet. For the runtime builder:
  `database` for the store; `objects` for the parsers; a
  `PdfParser` and `DocxParser` in `IngestService`'s parsers, and
  `PinnedPageReader` as its reader; `ClamAvScanner({"connect": ...})` with
  `open_local_stream` bound to clamd's host and port;
  `KnowledgeLifecycle(store, index, objects)`, and a repeating job for each
  organisation that calls `remove_deleted_files`; the group `documents` in
  whatever installs a release.
- No parsing sandbox: the parsers run in a thread of the process. The time limit
  is checked between pages, operators and paragraphs, not inside one call of a
  library. A parser reads the file again after the scan, so the object key must
  not be rewritten in between.
- PDF Arabic order is pypdf's: right for text drawn left to right in visual
  order, which is tested on a made-up file only. Mixed lines with numbers, and
  text stored in reading order, may come out wrong. Real files must be tried.
- Word: headers, footers, footnotes, comments and text boxes' fallbacks are not
  read; text hidden by a style, not on the run itself, is kept.
- A file put in the store by an ingestion that then failed, with no version, is
  not queued for removal.
- ClamAV over a Unix socket is not built.
- `ErasurePort`: no knowledge row is keyed to a person. `expire` deletes
  documents not changed since the date, and sees no legal hold: the caller must.
- A model route's `fallback_route_ids` may name a route that went with a
  workspace.
- Two uploads of one file at the same moment: one fails on the version number,
  or an older one is published last.
- `secret_refs` provider and version are not kept with a source.
- Long lines that the line gate would refuse are in other modules (X client,
  conversations store, effects, several tests); not changed here.

## Behaviour and audit (same branch)

Not run: no test, no database. `tests/test_behaviour_core.py` (11) and
`tests/test_audit_core.py` (5) collect. `behaviour/0002` was not applied.

Built: `behaviour.store.postgres` (versions kept by a trigger that refuses a
change with no member named; restore; confirmed occasions), the profile, style,
stance and occasion services, the tabular Hijri calendar, careful defaults in
both languages, `PostgresAuditLog` (append, query, head, verify, export) and the
audit service's record, search, verify and CSV/JSON export.

What holds: only a member with `behaviour.manage`, `stance.manage` or
`template.manage` changes behaviour, and no method that changes it takes a
person's message. `profile()` asks no right: drafting reads it. A calendar date
changes nothing until staff confirm it. An audit entry keeps identifiers,
numbers and flags only; a workspace member reads that workspace only.

Open: Ramadan posting hours (needs prayer times); the calendar table, Nager.Date
and Calendarific sources; reply language and dialect are stored and left to the
agent; sealing, SIEM and audit from events. Without a seal, entries removed from
the end of the chain are not noticed. A broken chain is logged, and
`audit.chain_broken` is not published. A user agent is not recorded.

For the runtime builder: `PostgresBehaviourStore` and `PostgresAuditLog` take
`database`; `OccasionService((IslamicOccasions(),), store)`;
`BehaviourService(store, occasions)`; `StanceService(store)`;
`StyleService(store, models)`; `AuditService(log)`. For the agent: call
`BehaviourService.profile_for`, not the store, to get the occasion's voice.

## The staff's inbox and backups (same branch)

Built. No test was run and no database was used.

- `conversations/services`: `inbox.py`, `private.py` (threads), `drafts.py`, with
  `access.py` (rights and audit), `exchange.py` (what is shown) and `upkeep.py`.
  Migration `0056_inbox.sql`: `conv_threads.read_at`,
  `conv_inbox_items.escalation_reason` (cleared when the words are erased).
- Job `conversations.inbox.return`: adds new interactions to the inbox (last 30
  days), brings back snoozed items, and reopens items assigned and untouched for
  24 hours. It needs the part `inbox_upkeep`.
- `deploy/backup`: `backup.sh`, `check.sh`, `erasures.sh`, `restore.sh`,
  `restore-drill.sh`. No Python starts a process.
- `BackupRunner.reapply_forgets`. The `deploy.backup.*` and `deploy.restore*`
  options stay stubs: their methods cannot run `pg_dump`.

What holds:

- A write to an item names the `updated_at` it read; a later writer is refused.
  A draft's new version names the next number.
- Private items and drafts need `dm.view`; reading their words writes
  `private.read` with no words. Empty words are returned with why (`taken`).
- A member sets a draft only to discarded, or a rejected one back to drafting.
- A restored database is closed until the erasure list is replayed, and starts
  with the stop switch engaged.

Still open:

- Composition builds none of these services: `database`, `send`
  (`FlowService.reply_now`), `approvals`, `registries`, `inbox_upkeep`.
- No `restore-forgets` role. Until it exists, a restore whose ledger has
  unapplied entries stays closed.
- `api/reads.py` (staff-accounts) reads a draft with `draft.view` alone, also a
  private one, with no audit line. It should use `DraftService.versions`.
- Migration number: memory-core has `0055`; renumber in the join if needed.

## Erasures after a restore, and asking for approval

Built. No test was run and no database was used.

- `deploy/backup/erasures.sql` writes, from the catalogue of the database in use,
  every row that exists (digest of its primary key) and its empty or closed
  columns. `replay.sql` removes and empties the rest, then adds the network
  deletions, forgets and consent withdrawals the backup did not have. A table
  added later is covered. `gates.primary_key_problems` refuses a table with no
  primary key, and the export refuses it too. A snapshot, not an append-only log:
  no module has to remember to write to it.
- The dump and the object folder are encrypted with `secrets/kazsocial_backup_key`
  (`openssl rand -hex 32`; `KAZSOCIAL_BACKUP_KEY_FILE`). A file is put back only
  when it is missing and the list names it with the same content.
- `ApprovalService.request` is wired: a member's request for a draft, with the
  flow's policy, closing time and one-pending rule; at least one approval.

What the operator should know:

- The restore removes whatever the list no longer names, also what was deleted by
  mistake. To undo a mistake, restore with a list taken before it (the backup's
  own `erasures/` at the latest), and erase again by hand what was erased since.
- A list older than the latest erasure lets that erasure come back: the list is
  as fresh as its last run.
- A migration that drops a table or changes a primary key after the backup makes
  the restore stay closed; restore with that version's list, or upgrade steps
  must say what to do.
- Not covered: files in MinIO or S3, and a folder other than
  `/var/lib/kazsocial/objects`. Encryption is AES-256-CBC without a signature;
  the checksums find damage, not tampering.

Still open:

- A member's request sends no chat card and nothing publishes the approved draft:
  both live in `modules/flows` (agent-core). The web queue shows the request.
- Composition builds no `DraftService`; it needs `database` and `approvals`.
- `api/handlers.py` and `api/reads.py` (staff-accounts): give `Reads` a `drafts`
  field holding `DraftService`, and make `Reads.draft` return
  `await self.drafts.get(ctx, draft_id)` and
  `await self.drafts.versions(ctx, draft_id)`; drop its own `_require`.


## A member's own replies and posts

Built. No test was run and no database was used.

- `FlowService.submit_reply` sends a member's submitted reply or new post by
  the one path every reply takes: a waiting run, the card, the governor again
  after approval, the final question, the journal, one attempt. It always asks
  the approval policy. A new post hangs on its draft and version.
- The card says who wrote the words, and for a new post that it is a new
  public post. The writer is told when it is refused, expires or ends late.
- A submission may name a time it must not leave before (flows 0023). It can be
  changed or taken back until it begins. An expired approval does not send.
  Over an hour late it is not sent and the writer is asked to submit again.
- A submission that ends without going reopens the draft and retires its
  approval (flows 0024, conversations 0064, governor 0040).
- The agent writes a post from a brief as the member's draft (`draft.create`).
- `FlowService.delete_post` deletes one of our own posts (`post.delete`),
  through the governor and the journal. A post the platform reports deleted is
  marked deleted (conversations 0065).
- Touched outside this module, all small: X got `publish` and `delete`
  bindings, and its "engaged first" floor now applies to replies only
  (x-client); the card and the writer's notice (channels).

Composition (telegram-desk) must pass:

- `DraftService(store, registries, database, approvals, flows=flow)`. Without
  it, submit only opens a request and nothing is sent.
- `FlowService` needs `drafting`, the governor, the effect service and a chat
  approval desk, as it does for replies.

Routes (staff-accounts) and screens (web-pages):

- `POST /v1/drafts/{id}/submit` with an optional `send_at` (with its time
  zone; the screen shows and takes the workspace's zone).
- `PUT /v1/drafts/{id}/schedule` (`at`) and `DELETE /v1/drafts/{id}/schedule`
  to `DraftService.schedule` and `unschedule`.
- `POST /v1/drafts/from-brief` (account, topic, points, links, language,
  persona) to `FlowService.draft_from_brief`.
- `DELETE /v1/publications/{id}` to `FlowService.delete_post`, with a
  "this cannot be undone" question; a publications list that shows state
  `deleted`.

Still open:

- A deletion that needs a person has its own request (subject `action`, the
  publication; governor 0041) and cards; approval carries it out, once. It
  needs the sent words still kept, else it is refused where approval is asked.
- The X client's `delete_post` gets an effect id of the adapter's own, not the
  journal's; x-client should check that its client accepts it.
- A reply edited while it waits is asked about again, as before; an edited
  post is refused and submitted again.
- Threads, several posts at once, campaigns and repeated posts: not built.

## A member's own posts in the web

- Routes: `api/publishing.py`. New migrations: governor 0041, conversations
  0068, tenancy 0019. Screens `/compose`, `/calendar`, `/published`, looked at
  in the built-in browser with made-up data only (desktop, and published on a
  phone width).
- Open: none of it has run against the server or a database. The delete button
  shows to anyone who sees the list; the server refuses without `post.delete`.
  A refused or rejected deletion tells nobody after the request is decided.
  The agent's help is in the web page's language, with no persona chooser.

