# Round 7: the desk, the key file, LINE

Branch `r7-desk`. Findings 8 to 13 of the round 7 review. All reproduced:
`tests/test_round7_desk.py` failed on the unrepaired code (GitHub run
51650594100, 10 failed; the 2 that passed state what must stay an error).

## What was wrong, and what holds now

- **8.** A master key file that could not be read was a `ConfigError`, which
  is an answer, so LINE ended an approved reply with "no access token is
  stored". It is now `CouldNotTell`, on the encrypting side too, so the work
  is kept and a reply token is not dropped. No path configured, and a key that
  is not 32 bytes, are still `ConfigError`. A file that is not there counts as
  unreadable: a volume may not be mounted yet.
  - The same fault was in the Mastodon example (any failed read of the token
    refused the reply) and in the two request signers (a failed read was "no
    secret"). A read that did not happen now raises in both. Discord's card
    send was already retryable; Bluesky and Slack resolve no secret at a send.
- **9.** LINE's "Status codes" table says 401 is "Valid channel access token
  is not specified", so a 401 raises `CredentialsRefused`. The page does not
  name expiry or revocation beside it. 403 stays a refusal of that send.
  After a new token is stored, the account must be saved as connected with a
  later `connected_at`.
- **10.** The key file was read on the event loop. It is read in a thread of
  its own, one at a time for each file, and a caller waits at most 5 seconds.
  It is read before the key's lock is taken.
- **11.** One chat connection that was stopped, unreadable or faulty ended the
  delivery for those after it. Every connection is now asked, then the first
  fault is raised, so the run keeps trying. A card already sent is not sent
  again. A stop of the organisation or the account still stops every desk. A
  connection with no installed adapter no longer fails all the others.
- **12.** A code shown outside a direct chat is spent whatever the sender's
  attempt count. Over the limit, a direct chat still reads nothing.
- **13.** A card keeps the chat it was sent to (`sent_chat_id`, migration
  `channels/0012`), stored before it leaves. An owed record takes it from
  there.

## Changed tests

- `tests/test_vault_postgres.py`: `LocalMasterKey._master` is now a coroutine,
  so five lines run it. The assertions are the same.
- `tests/text_columns.toml`: the new column is an identifier.

## Still open

- A chat connection that is switched off is passed over, as before (and as
  `tests/test_round4_approval.py` asks). It is now logged. Its reviewers are
  not asked again until something calls `reviewers_changed`.
- A suspended organisation or a switched-off channel takes in no message, so a
  code shown in a group then is not spent. It still ends after 15 minutes.
- A card stored before migration 0012 has no destination and takes the link's
  chat of the day.
- Within one connection, a fault at one reviewer still waits the next try for
  those after them.
