# Knowledge core (branch `knowledge-core`)

Nothing here has been run: no test, no database. `tests/test_knowledge_core.py`
is written and collects (22 tests). The migrations were not applied.

## Built

- `knowledge.store.postgres`: every method of the store, the index and the
  erasure port. Migration `0002_answer_drafts.sql` lets a draft answer have no
  approver, and requires one for an approved answer.
- Parsers on the standard library: plain text, Markdown, HTML, CSV, JSON.
- Services: collections (save, audience, archive), approved answers (propose,
  approve, withdraw, match), ingestion (upload, scan, web page, parse, new
  version, chunking, embeddings, reindex), expiry, version compare and restore,
  search, rerank, citations, fenced context.
- `tests/test_platform_catalogues.py` lists the six new wired adapters.
- `IngestService` takes a new last argument, the object store.

## What holds

- A context bound to a workspace reads its workspace and what is tenant-wide,
  and writes its own workspace only. With no workspace it manages everything,
  and its search reads what is tenant-wide only.
- Search reads only the current version of an indexed document in a collection
  that is not archived. A new version is published in one last statement, so a
  broken one leaves the old one found. Old versions keep their chunks and
  vectors, for restore.
- Restricted collections, and collections naming their own embedding model, are
  indexed by words only. `IndexQuery` carries no model name, so meaning search
  compares the vectors of the model written last with the question's size.
- Words search handles the Arabic article and its common prefixes, and an
  English final "s". There is no other stemming.
- A file not scanned clean is never opened. A skipped or failed scan is not clean.
- An approved answer in no collection counts as public.

## Still open

- Stubs: PDF, DOCX and the other parsers; OCR; connectors; sitemap; sync;
  owner reminders; retention with legal holds; answers from approved replies
  (they would keep a person's words with no deletion path).
- Nothing builds these services yet: the composition root must pass
  `database` and `objects` in the adapters' config.
- Upload needs a wired malware scanner, and web import the pinned page reader
  (`security.read_url.pinned` is a stub).
- No parsing sandbox: the parsers run in the process, within size limits. A
  parser reads the file again after the scan, so the object key must not be
  rewritten in between.
- A deleted document's stored file stays in the object store.
- `ErasurePort`: no knowledge row is keyed to a person, so a subject request
  finds nothing. Member ids (`uploaded_by`, `owner_id`, `created_by`,
  `approved_by`) are not reported. `expire` deletes documents not changed since
  the date, and sees no legal hold: the caller must.
- An answer whose workspace is deleted becomes tenant-wide (its column is set
  to null). A collection does not: it is hidden from search.
- Two uploads of one file at the same moment: one fails on the version number,
  or an older one is published last.
- `secret_refs` provider and version are not kept with a source.

## Next for a first version

PDF and DOCX. Proposed: `pypdf` (BSD-3-Clause) for PDF text, with `pdfplumber`
(MIT) only if tables matter, and `python-docx` (MIT) for Word. Check the current
licences before adding them, and give each its line in `SDK_HOMES` if the gate
asks. Arabic reading order in PDF text needs its own tests on made-up files.
