# Runtime jobs and composition

Not tested: no test was run. `tests/test_runtime_jobs.py` was only collected.
No database loaded `runtime_jobs`.

## Built

- `kernel/jobs.py`: `Job(name, every_s, step, option_id)`. A module adds jobs in
  its own `jobs.py` as `JOBS`; no core edit.
- `runtime/services/jobs.py`: the runner. A claim per organisation and job in
  `runtime_jobs` (migration runtime 0001), 180 s lease, 60 s step limit, due
  times on the clock's grid, doubling wait after failures up to an hour, two
  organisations at once, turns rotate, inactive organisations start nothing.
- Jobs: `channels.deliver_due` (30 s), `notify.events` (30 s),
  `notify.digests` (hourly), `notify.escalate` (5 min), `knowledge.expire`
  (hourly), `x.sign_in.expire` and `x.tokens.refresh` (5 min). The refresh asks
  the stop switch first and needs `x.auth.oauth2_pkce` on.
- Composition builds the model gateway (adapters read from the organisation's
  provider rows for each call), moderation with it, knowledge services and,
  with a client factory, X's records, sign-in, app bearer and quota ledger.
  What is off is logged and kept in `Runtime.off`.
- `tzdata` on Windows only. X's `max_text_length=280` is gone.

## Chosen

- `RuntimeNeeds.xdk_client` is handed in: no factory exists in this tree.
- A given `RuntimeNeeds.models` still wins over the built gateway.
- Without `model_policy` the built gateway asks local models only.
- `notify.events` waits a minute before it reads an event, looks one hour back
  on its first run, and repeats an event whose notice failed.

## Open

- No policy reader for models is built from the organisation's settings.
- No object store is wired (`objects.local` is a stub), no malware scanner or
  page reader, so knowledge uploads do not work.
- No staff service is built.
- Moderation's link and bot checks are stubs, so those checks cannot be told.
- `notify.events`: an event committed more than a minute after a later one was
  read is passed over.
- A job that always outlasts 60 s is cut each time and only logged.
