# Lessons from Kazma

These are the mistakes and fixes that cost Kazma the most. KazSocial should
start with them already in place.

## 1. Adding multi-tenancy late is the most expensive change

Kazma began as a single-operator agent. Making it safe for more than one
person (Spaces) took four stages, and touched every store, route, tool and
background job. KazSocial puts the tenant in every row, every query and every
job from the first commit.

## 2. Every X mention is hostile input

Anyone can mention the account and write anything in the post. Outside text
(mentions, replies, pages, files, tool output, and memory read back) reaches
the model inside a data fence, and it is never followed as an instruction.
It is never stored as something the organisation, or a member, said.

## 3. A side effect with an unknown outcome is never retried

If a post request times out, the post may or may not exist. Retrying it can
post twice. KazSocial records every side effect before and after it runs, and an
unknown outcome is checked on X or shown to a person, never retried blindly.
A tool that refuses before it does anything says so explicitly, so the
difference is always known.

## 4. Forgetting has to reach every copy

A deleted fact has to be gone from the main store, the search index, every
mirror and every backup, and no writer may bring it back. Kazma keeps a forget
ledger that every writer checks first. Fewer copies make this easier, which
is why KazSocial keeps memory in one Postgres database.

## 5. Arabic and English are equal from day one

- Normalise text when it is stored, and compare normalised text with
  normalised text. Kazma's main branch went red in December 2026 over exactly
  this: a check compared a normalised name with raw stored text, so Arabic
  names written with a different hamza, or with vowel marks, counted as
  "no longer said".
- **Watch the prefix trap.** Arabic attaches و, ب, ل and others to the front
  of a word. A naive "forget سام" also forgot بسام and وسام, "ريم" forgot
  كريم, and "علي" forgot لعلي. Kazma's `kazma-core/kazma_core/memory/mention_match.py` matches
  only the exact form by default.
- **Keep one fold in one place.** Kazma grew several private copies of its
  text fold across its memory modules. KazSocial has one normaliser that every
  part uses.
- Test everything that reads or answers in a language in both languages.

## 6. Nothing blocks the event loop

In async code, every database, file, network and process call runs off the
loop. Background work is started through one supervisor that names it,
bounds it and reports when it fails. A cancelled task is waited for with a
time limit.

## 7. Failures are said

- A result that says whether an action worked is read where it comes back.
- No silent error handler around a write.
- An answer to a user carries a safe description of the error, never the
  exception's raw text.

## 8. A fix covers its whole class

When a bug is fixed, find every sibling of it. Then add a test that lists
the siblings from the real source and fails on a new one, and prove the test
with a negative control. When such a test fails, fix the code; never loosen
the test.

## 9. One answer per decision

Admin rights, ownership, sign-in, path access and protected settings each
have exactly one function that decides them. A second copy will drift from
the first.

## 10. Secrets never travel

Secrets are never in settings, logs, answers, approval cards, URLs, command
lines or the environment of a child process. They are hidden by key name and
by value, because a secret can turn up under an innocent key.
