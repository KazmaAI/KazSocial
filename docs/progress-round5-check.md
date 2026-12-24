# Round 5, set C: the module check (branch r5-check, base b8a3e08)

Tests: `tests/test_round5_check.py`.

## 6. The runtime role held more than its own grants

Wrong: only effective table privileges were asked, so an inherited column grant
on `users.email` passed. All 22 ways in the test were accepted before.

Holds: `prepare_runtime_role` asks every role the runtime role is a member of
(inherited, `SET ROLE` only, or admin only) and refuses, changing nothing:
superuser, bypassrls, createrole, replication, a `pg_` role; ownership of any
object; default privileges on tables or schemas; `CREATE` on a schema or the
database; `truncate` or `trigger` on any table; any table or column right on
the four sign-in tables; a write on a shared table, on a column too; any reach
to a view or foreign table without `security_invoker` (extension views aside).

Looked at: `_no_shared_writes` and the `revoke all` (a table-level revoke takes
direct column grants too; no change); the module check's probe role in
`testing/check.py` (made by the check in its own disposable database; no
change); `kazsocial.start` and `first_reply.py` (no other role is made).

Not checked: `security definer` functions an operator added, functions owned by
others, large objects, foreign-data user mappings, the `MAINTAIN` privilege
(PostgreSQL 17 and later only), and tables in schemas KazSocial does not create.

## 14. The check did not test account webhook secrets

Wrong: the signed fixture's secret was written into `config["secret"]`, so a
network verifier that read the setting passed and ignored every account.

Holds: the check gives the secret as the runtime does (`verifying_with` for a
network, the argument for a staff channel) and puts a value no account has in
`config["secret"]`. Both guides say so; they no longer tell an author to read
the secret from the config.

Looked at: the stale, altered-body and wrong-secret cases, the parse of the
signed event and the hostile bodies all use the same path now. Staff-channel
verifiers take the secret as an argument; the desk resolves it per connection.
`accept_challenge` has no config fallback by contract (no change).

Tests changed: `test_outside_conformance.py` (three made-up verifiers) and
`test_module_profile_path.py` (one) read `config["secret"]`, the fault itself;
they read `webhook_secret` now.

## 15. The webhook check could pass an intake that stores nothing

Wrong: the runtime drive sent unsigned sample input, which a right verifier
refuses, and the signed check compared external ids only.

Holds: for each wired webhook network the signed fixture goes through
`Host.receive_webhook` with two accounts on one address. The item must be
stored (message or event) for the account the fixture names, so a wrong
network, account or kind fails. With the two secrets exchanged nothing may be
stored.

Contract: `SIGNED_WEBHOOK` of a wired webhook network needs `external_id` and
the new `external_account_id`. Both guides, the LINE example and the network
starter say so.

Looked at: staff channels. Their intake is the desk's, takes one connection and
has no account or kind to get wrong; their check is unchanged (the signed event
parses, by external id). Polling and stream intake are driven as before.

## 16. The check did not lend `template_name`

Holds: the check lends it (a `TemplateName`, or None for one template), a test
holds `gates._LENT` equal to `composition._LENDABLE`, and a wired
`send_private` that declares it is called with an approved template, which has
to finish, and with an unavailable one, after which nothing may be sent.

Looked at: every entry of both catalogues (`store`, `journal`, `flows`); the
others matched. If set S changes `template_name`, the stand-in here has to
change with it.

## 17. A one-row-per-organisation table failed the isolation check

Holds: when the second insert for the same organisation is refused, the probe
takes the placed row away, inserts it again and undoes both. The deletion proof
drops, in its own disposable database and after row security was checked, each
unique key on nothing but `tenant_id`, `workspace_id` and `account_id`, because
it needs a control row beside the row it deletes.

Looked at: the reassignment and the write for another organisation (row security
refuses both before any key is checked; no change). The text rule
`tenant_id uuid not null` still has to be written, as the guide says, also on a
primary key.

## 18. The generator checked one module id and wrote another

Holds: the id (prefix and kind) and the table prefix (from the prefix) are
derived once and used by the collision check, the manifest, the entry point and
the migrations. A channel copy's tables start with `<name>ch_`.

Looked at: every `place`/`desk` replacement in `_rewrite`. Package and folder
names stay `kazsocial_<name>_<kind>`, which differ by kind; the network's SQL
functions keep the name and the channel starter has none.

## 19. The short runtime example needed a populated installation

Both guides said it starts from an empty database. They now list the rows it
needs and point a first run to `scripts/first_reply.py`. The docstring in the
printed block changed with them.

Looked at: the other "empty database" claim, the full script's, which
`tests/test_empty_to_reply.py` runs on an empty one.

## 20 and Telegram 2. The printed private flow did not run or match the starter

Wrong: it named `place.message`, which the starter does not declare, and an
active `POLICY` flow with no policy, which the database refuses
(`flows_check`).

Holds: it names `place.private_note`, uses `AUTOMATIC` (the private approval
setting still decides), and both guides say what the starter still lacks to
send privately. Tests run the printed block into the database.

Test changed: `test_round4_check.py` expected `place.message`.

Not done, for set S (flows' files): creating an active `POLICY` flow with no
`approval_policy_id` still answers with the database's `CheckViolation`
instead of a plain sentence.

Looked at: the other printed flows in both guides.

## Reddit 1, 9, 10. The check's stand-ins were too thin

Wrong: a module's own `http` from `for_check` was ignored; the stand-in vault
only resolved; `get_account` lacked most fields (`connected_at`).

Holds: the module's `http` takes the client's place and is counted; the vault
keeps what is put or rotated; account, person, interaction and thread are the
ports' own dataclasses. Both guides name the ids the check sends.

The key-prefix request of item 9 was already in the guides.

## Reddit 2. A float in `fixtures.ROWS` stopped the check with a bare TypeError

Holds: the check writes `float`, `Decimal`, `date`, `datetime` and `None` too,
and any other type is refused naming the file, table and column.

## Reddit 3. The install line used whatever `python` is on PATH

Holds: it names the checkout's `.venv` interpreter, or the one running the
script.

## Telegram 13. The check was silent for minutes

Holds: it prints a line before each long step: each module's code and
behaviour check, the disposable database, and each deletion proof.

## Telegram 4. No webhook example from start to stored item

Holds: both guides print `connect_and_receive` (secret into the vault,
`save_account` with the reference, `open_webhook`, `receive_webhook`), and
`examples/line/tests/test_runtime.py` runs it as printed.

Not done: the example reads LINE's account shape; another platform changes the
network id and reply window.

## Telegram 3, 5, 6, 8, 9, 10, 14, 15, 16 and Reddit 6, 11, 12, 14, 15, 17, 19, 20, 21

Guide text only, both languages: which URL tokens are masked; a `ConfigError`
from a send is `unknown`, not a refusal; `reconcile` may always say `unknown`;
SQL from an adapter; a webhook address is registered by hand; how to start a
Postgres; how to mark an option wired; what in the starter is sample; what to
do when terms cannot be read; `permit.action`; an adapter adds nothing to the
approved text; the "not wired yet" notice on an approval option; what `check`
may read. README now links documents 09 and 10.

Reddit 6 not done in code: the check cannot refuse on "terms not read",
because a `Notice` has no field for it. It would take a `read` flag on
`profiles.ports.Notice`, parsed in `profiles/services/profiles.py`, and a
refusal in `testing/profiles.py` for a wired outward action of that network.

## Reddit 16 and 18. Two messages that said too little

Holds: an event kind that is also an interaction kind is refused with that
reason. An adapter with no option marked wired still passes, and the check now
says it cannot send or receive while its methods raise NotWired.

## Finding 15, follow-up. The LINE check logged an error while passing

The intake the check drives had no `seal_value`, so a delivery with a reply
token logged "A reply token was not kept: AttributeError". The stand-in vault
now seals.
