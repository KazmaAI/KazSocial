# grok-check progress

Claude moves the narrative into docs/09 when merging. The settlement table
in docs/09-progress.md is updated on this branch, as this round required.

## Where we are

Branch `grok-check`. The review round is committed, `864f20b` through
`7c44b8c`. 2,488 tests passed. The catalogue is unchanged: 2,700 options,
123 wired. Mastodon still fails the module check for the same reasons.

## What was built

### Third 20 — an extra module needs its own profile and inputs

Commit: `f15c2f6ed32b60148869610793aaf2573bed28a4`.

SQL computes the permitted closure from the selected profile and the
catalogue. `profile_module_catalog` gains kind `member`: the modules a
profile names. `kazsocial_profile_member_closure` adds what those modules
require. A module in the call that this closure does not explain is an
independent addition. It must ship exactly one profile, and every input of
that profile must already be stored or be in this call's settings. A module
with no profile, or with more than one, is refused. The root profile's own
input check is unchanged.

Choice: an independent module is accepted when its single profile's inputs
are satisfied. The alternative, refusing every module outside the root
closure, would reject a real second module that does bring its inputs.
Dependencies of an accepted module are part of its closure, so they are not
asked for a profile of their own.

The catalogue now records member rows (`_catalog_rows`). No option was
added. `scripts/gen_catalog.py --check` passed. docs/05 was not regenerated.

Test: `test_an_extra_module_without_its_inputs_is_refused`. It failed before
the fix: adding i18n together with Mastodon, whose dependencies and governor
settings were present and whose contact address was not, stored Mastodon.
The same call with `ops@example.com` stores Mastodon. That second half is a
regression guard; it would also have passed before the fix.

Affected tests run: 226 passed
(schema 92, profiles 28, platform schema 17, gates 37, kernel gates 41,
settlement 3, doc paths 5, storage migrations 3). The schema loaded.
No test was edited to make it pass. No gate was loosened.

### Third 21 — an enable rechecks the dependency closure under the lock

Commit: `f790014a947967755a7df859a2b4af7a96781caa`.

`kazsocial_guard_enabled_closure` is a deferred constraint trigger on
`profile_modules`. At the end of the transaction it re-reads the row and
walks the whole requirement closure. A module that is on while something it
requires is off raises, and the transaction rolls back. Direct choice, add,
remove and apply all write `profile_modules`, so they all meet it. The
profile lock is an advisory transaction lock, so it is still held when the
trigger runs.

Choice: a deferred constraint trigger, not a before-row check. One statement
can enable a module and its dependency together. A row trigger would see the
dependency still off and refuse a valid call. The trigger reads the row
again, so a module that ends the transaction off is not checked.

Test: `test_a_deliberate_enable_cannot_skip_its_dependency`. It failed before
the fix. Two connections. The remover holds the profile lock, turns storage
off, and commits only when `pg_locks` shows the enable waiting on that lock.
The enable then commits. Before the fix the result was `security:true` and
`storage:false`. The synchronisation is the lock grant and the waiting lock,
not a sleep. A 30 second statement timeout only stops a lost session.

Affected tests run: 227 passed
(schema 93, profiles 28, platform schema 17, gates 37, kernel gates 41,
settlement 3, doc paths 5, storage migrations 3). The schema loaded.
No test was edited to make it pass. No gate was loosened.

### Third 36 — add_module returns the committed effective state

Commit: the commit that adds `0017_committed_state.sql`.

`kazsocial_add_module` returns jsonb read after its writes, in the same locked
transaction: each module it touched, and each option of those modules with
enabled, off_cause and removed_with. When `write` returns that text,
`add_module` uses it and drops the proposal. An option already on stays in
the result. A removal this call turns back on is on. A row this call inserts
is on. An organisation off stays off. An unresolved option stays off and is
named. When `write` does not run the statement, the same rules are applied
to the origins just read, including an option the profile does not name
that is already on.

Choice: the service prefers the SQL payload. The pre-write calculation is
only the fallback for a caller that collects the statement and runs it
later. The new test runs the statement and therefore checks the payload.

Test: `test_add_module_reports_the_committed_options`. It failed before the
fix. The second addition omitted `bluesky.fetch_new` from `stored_options`
while the database kept it enabled. The same return names `bluesky.like`
(inserted by this call), `bluesky.publish` (restored, then already on),
leaves `bluesky.reply` out (organisation off) and names `bluesky.quote`
as unresolved.

Affected tests run: 228 passed
(schema 94, profiles 28, platform schema 17, gates 37, kernel gates 41,
settlement 3, doc paths 5, storage migrations 3). The schema loaded.
No test was edited to make it pass. No gate was loosened.
`scripts/gen_catalog.py --check` passed. No option changed. docs/05 was
not regenerated.

## Settlement

| Item | State | Test |
|---|---|---|
| Third 20 | settled | test_an_extra_module_without_its_inputs_is_refused |
| Third 21 | settled | test_a_deliberate_enable_cannot_skip_its_dependency |
| Third 36 | settled | test_add_module_reports_the_committed_options |
| Third 22 | settled | test_a_plugin_that_claims_another_modules_action_is_refused |
| Third 23 | settled | test_an_advertised_action_without_a_binding_is_refused, test_a_reply_bound_to_a_person_is_refused, test_a_publish_bound_to_an_external_id_is_refused |
| Third 24 | settled | test_a_wired_reply_that_raises_for_its_own_action_is_refused, test_a_wired_card_that_returns_nothing_is_refused, test_a_wired_card_without_an_external_id_is_refused |
| Third 25 | settled | test_a_wired_verifier_that_rejects_every_request_is_refused |
| Third 26 | settled | test_a_ref_suffix_is_still_a_content_copy, test_a_foreign_key_text_column_is_still_a_content_copy, test_a_duplicate_reference_is_not_counted_as_protection, test_a_kind_only_change_leaves_the_other_account |
| Third 27 | settled | test_a_permission_error_is_not_row_security |
| Third 37 | settled | test_a_declared_action_without_a_binding_is_refused, test_a_table_is_not_a_choice |
| Third 38 | settled | test_a_table_in_another_schema_is_refused, test_a_view_is_an_unsupported_relation, test_an_unaccounted_relation_is_named |
| Third 39 | settled | test_a_changed_default_is_a_different_call_shape, test_a_keyword_only_parameter_is_a_different_call_shape, test_a_network_at_layer_7_is_refused, test_the_check_refuses_a_request_that_meets_the_stale_mark |
| Third 40 | settled | test_every_code_has_its_own_text, test_a_bare_sentence_is_not_matched, test_a_collision_passes_owner_and_claimant_as_fields, test_a_webhook_failure_is_not_the_option_id_remedy |

### Third 22 — a plugin cannot claim another module's action

Commit: the commit that changes `action_option_problems`.

A collision now reads `owner=<module> claimant=<modules> options=<ids>`.
The claimant list is every module that declared an option for the action,
sorted. The network check keeps the line when this module is the owner or a
claimant. `build_registries` refuses the same lines, and that is what
`registries_at_start` uses, so start refuses the collision too.

Choice: one line that names every claimant, rather than a second copy of the
line for each module. The check matches the `owner=` and `claimant=` fields,
so a line that starts with `conversations:` is still kept for `sample.network`.

The new test failed before the fix: the network check returned no problems.
It adds `sample.reply` with `action="conversations.reply"`.

Tests whose text changed, and why:
- `tests/test_action_kinds.py`: the two collision sentences now carry
  `owner=` and `claimant=`. The old sentence listed option ids, or only the
  owner's prefix, so the claimant's check dropped it.
- `tests/test_kernel_registry.py`: the outside sample's `outside.publish`
  kind now has the option that owns it. Startup refuses a kind with no option.

Affected tests run: 184 passed
(outside conformance 39, action kinds 9, kernel registry 11, kernel gates 41,
gates 37, settlement 3, doc paths 5, module template 39).
`scripts/gen_catalog.py --check` passed. No option was added.

### Third 23 — a binding must cover the action and match the role's arguments

Commit: the commit that changes `_ROLE_NAMES` in `testing/binding.py`.

Every action kind the module declares needs a row in `ACTION_METHODS`. A
role matches the method only when the parameter names are the ones that role
passes. `person` and `in_reply_to` both take five arguments; `person` passes
a person id and `reply` names a post id, so that binding is refused.
`external` and `new` both take four; `publish` names `content`, so binding
it to `external` is refused. The drive's account, post, person, conversation
and content values are five different strings.

The three new tests failed first. Each check returned no problems.

Affected tests: the gate run after the line wrap was 88 passed (gates 37,
kernel gates 41, settlement 3, doc paths 5, and the two wrapped binding
tests). Outside conformance passed in the run before that wrap. Two
module-template checks failed while another pytest was using the same
containers, and each passed when run alone. `gen_catalog.py --check` passed.
No test assertion was loosened. The line-wrap only splits two asserts so
they fit the 100-character line.

### Third 24 — a wired method has to finish as the port describes

Commit: the commit that records a wired method's own failure.

A method is wired when its own option is wired, and otherwise when the class
option is. That is the same rule as `stub_problems`. A method that is not
wired may still raise `NotWired`. A wired method has to complete.

The probe still permits a call as `conversations.reply`. The drive calls the
module's own action. An unexpected exception there is
`{module}: {action} {method} a wired method raised {Type}`. It is not also
reported as a permit the method accepted. A wired return has to be the port's
declared result. The annotation is taken from the port when the override
declares none. `send_card` returns `SentMessage` with a non-empty external
id. `EffectResult.external_id` stays optional: the port says it is present
only when the other side gave one.

Choice: the type check runs for every wired method, built-in and outside.
`test_every_stub_raises_not_wired_with_its_id` stayed empty, so no built-in
wired method returns the wrong type to the probe. No starter failed.

The three new tests failed first. Each check returned no problems.

Affected tests run: 203 passed
(outside conformance 45, gates 37, kernel gates 41, settlement 3, doc paths 5,
check step 12 24, intelligence contracts 9, module template 39). The schema
loaded. `scripts/gen_catalog.py --check` passed. No option was added. No test
assertion was loosened.

### The check supplies what a wired method reads

Commit: the commit that adds `XNetwork.for_check`.

`test_every_network_module_matches_the_contract` was red on HEAD. The drive
reported `networks.x: conversations.reply reply a wired method raised KeyError`,
and the same for `send_private`, twice each. `reply` and `send_private` read
`config["api"]`. The check built the adapter with the recording client only.

An adapter may define `for_check`. The check keeps the recording client and
fills only the keys the module adds. `XNetwork.for_check` returns the
in-process `FakeX` as `api`. It does not call X and it stores no X content.
The same merge is used when the stub probe builds the adapter. The KeyError
is not swallowed, and `networks.x` is not exempt.

`test_conformance.py` and `test_outside_conformance.py` passed. Gates passed
(gates 37, kernel gates 41, settlement 3, doc paths 5).
`python -m kazsocial.testing` passed for `bluesky.network`, `slack.channel` and
`discord.channel`, and failed for `mastodon.network`. No settlement row.

### Third 25 — a wired verifier accepts the module's own signature

Commit: the commit that reads `fixtures.SIGNED_WEBHOOK`.

A wired `verify_webhook` on an outside module needs `fixtures.SIGNED_WEBHOOK`:
the secret, the body, the timestamp and the headers. The check accepts that
request, refuses an altered body, a wrong secret and a stale time, and reads
the fixture's external id back from `receive` or `parse_webhook`. The result
has to be a boolean. A method that is not wired keeps the rejection cases
only, so a network with no inbound signature still returns false.

Choice: the requirement follows the method being wired, and it applies to an
outside module. A built-in class can stay wired while `verify_webhook` is the
closed false answer. Slack, Discord and Bluesky do not mark that method
wired, so they keep passing without a fixture.

The new test failed first. The check returned no problems.
`test_conformance.py` and `test_outside_conformance.py` passed. Gates passed
(gates 37, kernel gates 41, settlement 3, doc paths 5). Bluesky, Slack and
Discord passed `python -m kazsocial.testing`. Mastodon failed it.

### Third 26 — a name and a foreign key do not exempt a copy

Commit: the commit that stops treating `_ref` and a foreign key as exemptions.

A text column is a copy unless the catalogue shows an enum, a CHECK of
literals, or a CHECK that limits a reference to a form such as `secret://`.
An insert is rehearsed with fresh unique values before any tombstone. The
same shape is repeated under the tombstone, and only that refusal counts as
the deletion. A kind-only change is run with another account holding the
same external id, and that account's text has to stay.

`test_an_enum_or_a_foreign_key_is_not_a_content_copy` was replaced by
`test_an_enum_is_not_a_content_copy`. The old test treated a foreign key as
an exemption. That was the hole.

The new tests failed first. Deletion proof tests passed (21).
`test_conformance.py` and `test_outside_conformance.py` passed. Gates passed.
Bluesky, Slack and Discord passed the module check, including the deletion
proof. Mastodon failed the module check.

### Third 27 — row security is the catalogue and both tenants' views

Commit: the commit that reassigns a row's tenant and reads `pg_class`.

The probe role inserts a row for its own tenant, with a fresh value for each
unique column the fixture does not set. A cross-tenant insert counts as the
policy only when Postgres names row-level security. `42501` from a trigger is
another refusal. The owner's update that sets `tenant_id` to the other
organisation is refused, and both organisations' views are read afterwards.
`relrowsecurity` and `relforcerowsecurity` come from `pg_class`.

The new test failed first: a trigger raising `42501` passed the check.

`test_conformance.py`, `test_outside_conformance.py` and the gates passed.
Bluesky, Slack and Discord passed the module check. Mastodon failed it.

### Third 37 — a profile has to be able to run the network

Commit: the commit that refuses a table choice and an unbound approval.

A table option is not a choice, in the same sentence shape as a floor.
Government no longer lists `privacy.legal_holds` or `privacy.retention.rules`.
A profile that names a network must turn that network's option on, and it
must record the platform terms in both languages with a source. An approval
whose option only points at `ACTION_KINDS`, and whose action has no
`ACTION_METHODS` row, is refused. That includes a stub. `x.approval.quote`
is the case.

Choice: Bluesky's own declared actions (`bluesky.mute`, `bluesky.send_private`)
are also `ACTION_KINDS` stubs without a row of that id. Refusing every such
option fails `bluesky.network`, which this task requires to pass, and the
example cannot be edited here. The refusal is limited to approval options.
`test_the_four_profiles_match_their_declared_sets` dropped the two table ids
because they are no longer choices. `test_a_network_profile_must_set_the_circuit_and_the_approval`
now uses `x.network`, `conversations.approval.reply` and a terms notice.

Bluesky, Slack and Discord passed the module check. Mastodon failed it.
The gates passed. `test_conformance.py` and `test_outside_conformance.py`
passed on this profile logic.

### Third 38 — the inventory sees every application relation

Commit: the commit that inventories relations outside `public`.

The catalogue reads `pg_class` for every non-system schema. A relation is
named `schema.name`. Supported kinds are an ordinary table (`r`) and a
partitioned table (`p`), and only in `public`. A view, a materialized view
or a foreign table is refused. Any other application schema is refused.
A supported table that no migration diff recorded is an unaccounted
relation. Row security still comes from `pg_class.relrowsecurity` and
`relforcerowsecurity`, now keyed by that schema-qualified name.

Choice: `public` is the only supported schema. Proving tenant isolation in
a schema the probe is not granted would hide the relation again. Sequences
are not inventoried: identity columns create them, and refusing them would
fail modules that already pass.

The two module checks failed first. Each reported no problems. One created
`pike_app.notes`. The other created the view `public.reed_open`.

Bluesky, Slack and Discord passed the module check. Mastodon failed it
for the same reasons as before. Conformance, outside conformance and the
gates passed. `scripts/gen_catalog.py --check` passed. No option changed.
No test assertion was loosened.

### Third 39 — startup and the check share one readiness validator

Commit: the commit that shares `readiness_problems`.

`kazsocial.kernel.gates.readiness_problems` is what `start` and the module
check both call. It does not migrate or open a connection. It checks the
request window, the platform layer and, at startup, the call shape of each
network and channel port method. The check reports a method's shape through
the same `same_call_shape` comparison. A shape is the parameter's name, its
kind and its default. A network or a channel on a layer other than 6 is
refused. Layer 7 stays the runtime.

Choice: the validator lives in `kazsocial.kernel.gates`, which both sides may
import. `composition.py` was not edited. Startup still refuses a stale
window with the same sentence. A layer problem and a shape problem have
their own sentences.

The four tests failed first. A changed default and a keyword-only parameter
were accepted. A network manifest at layer 7 was accepted. An adapter
`timeout_s` of 60 was accepted by the check.

Bluesky, Slack and Discord passed the module check. Mastodon failed it
for the same reasons as before. Conformance, outside conformance and the
gates passed. `scripts/gen_catalog.py --check` passed. No option changed.

### Third 40 — each problem has its own code

Commit: the commit that stops matching English substrings.

`kazsocial.kernel.diagnostics.CODES` is the index. `note` writes the English
at the place that found the problem and takes the Arabic and the remedy
from the code. `explain` no longer searches the English. A sentence with
no code is `unclassified`. `owner` and `claimant` are fields on the
collision diagnostic. The check reads those fields. It does not parse them
out of the sentence.

`test_a_known_problem_has_arabic_and_a_remedy` and the flow-action and
simulator Arabic checks now pass a code. They used to pass a bare English
sentence for `explain` to match.

A webhook that raises `NotWired` is `webhook_raised`. A missing binding is
`no_binding`. Mastodon still fails, and those two no longer share a generic
Arabic sentence.

Bluesky, Slack and Discord passed the module check. Conformance, outside
conformance and the gates passed. `scripts/gen_catalog.py --check` passed.
No option changed.

### Review round — a secret form exempts only the column it forces

A CHECK exempts a column only when one conjunct is a positive anchored
`like 'secret://%'` on that column alone. Null is allowed. Negation, OR
with another predicate, and an unanchored pattern do not. On Postgres the
proof also tries the three values inside a rolled-back update and trusts
that result.

Tests that failed first: `test_a_check_does_not_exempt_a_column_it_does_not_force`,
`test_a_negated_secret_pattern_is_still_a_content_copy`,
`test_an_unanchored_secret_pattern_is_still_a_content_copy`.
`test_postgres_exempts_only_the_column_a_check_forces` asks the database.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — a unique column gets a value of its own type

A copied unique column used to be `u-<hex>` or `probe-<hex>`, including when
the column is a uuid, an integer, a date or a timestamp. The insert then
failed, and the proof called that failure tombstone protection. The value is
now one of the column's own type, and a second row does not reuse a date or
a timestamp. A foreign key keeps the value the source row already points at.
A column the module names in `ROWS` keeps that value: the deletion proof uses
it as the probe word when a check constrains the form.

`test_a_typed_unique_key_inserts_before_the_tombstone` failed first. The
copy put `u-<hex>` in `interaction_id` (`invalid input syntax for type uuid`).
The table has a uuid, an integer, a timestamptz, a date, and the composite
unique indexes `(seq, happened)` and `(parent_id, seq)`. `parent_id`
references `tenants`. `state` accepts only `alpha-<digits>` or empty, and
`ROWS` supplies `alpha-1`. The proof returns no problem.
`test_the_starter_deletion_passes_on_postgres` runs the same proof on the
network starter's `place_notes`.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons
(`creates_a_permit`, `not_fetchresult`, `returned_instead_of_raising_notwired`,
`webhook_raised`, `no_binding`).

### Review round — only a row-security refusal protects a tenant move

The reassignment proof used `when others` and treated every error as the
policy holding. A select policy refuses a new tenant before a table check
runs, so the test raises first, from a before-update trigger, and names
`larch_keep_tenant`. That error is its own problem. A message that contains
`row-level security` is still the policy.

`test_a_reassignment_refused_by_another_constraint_is_not_row_security`
failed first: the check reported no problems. It now names the constraint
and says the refusal was something other than row security.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — a signed webhook may send no timestamp

`SIGNED_WEBHOOK` names a `timestamp`, or `no_timestamp` as the `https://`
page that says the platform sends none. The stale case is skipped only when
that page is present. A missing timestamp with no page is reported.
`wrong_secret`, or a derived secret of the same shape, replaces
`secret + "x"`, which is not hex or base64. `no_body_binding` is the page
that says the body is not signed. Without it an altered body must be refused.
The proof runs for every wired verifier, including built-in Telegram.
A built-in method whose body is only `del` and `return False` (X's
`verify_webhook`) has no signature to prove. An outside module that wires
that stub still needs a fixture.

Tests that failed first: `test_a_missing_timestamp_is_not_a_silent_pass`,
`test_a_platform_that_sends_no_timestamp_skips_the_stale_case`,
`test_a_hex_key_is_not_proved_by_a_secret_that_will_not_decode`,
`test_a_shared_token_that_ignores_the_body_must_say_so`,
`test_a_built_in_wired_verifier_is_proved`.

Both guides document `SIGNED_WEBHOOK`. The channel starter shows it in
`templates/channel/kazsocial_desk_channel/fixtures.py`. Telegram's fixture is
`kazsocial.modules.channels.telegram.fixtures`.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — a platform is what it declares or implements

The layer check used the module id: `bluesky` and `acme.social` on layer 7
passed, and an id ending in `.network` failed even when the module was not
a platform. A platform declares `NETWORKS`, `CHANNELS` or
`CHANNEL_CAPABILITIES`, or an adapter subclasses `NetworkPort` or
`ChannelPort`. The module that defines the port is its home: conversations
defines `NetworkPort` and keeps its simulator without becoming a network.
The id is not read.

`test_a_platform_is_its_port_or_its_declaration_not_its_id` failed first.
It reported `bluesky.network` and said nothing about `bluesky`.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — startup does not load the check package

`collect_port_methods` lives in the kernel. `kazsocial.start` passes it the
network and channel ports and does not import `kazsocial.testing`. A file
under `src/kazsocial` outside `testing` that imports `kazsocial.testing` is a
problem. Start chooses the refusal from the problem's code
(`request_window`, `wrong_port_signature`), not from English words. A
wrong action call is `signature.bind` of the role's arguments. A fetch
that cannot take the intake arguments is reported the same way.

`test_nothing_outside_testing_imports_it`,
`test_start_does_not_load_the_testing_package`, and
`test_start_uses_the_problem_code_not_the_english`.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — a profile cannot turn on an unbound outward action

One function, `unbound_action_sentences` in the kernel, decides it. The
profiles service and the module check both call it. An outward network
action is one a network declares in its public or private actions, or in
its action kinds. The profile may turn it on only when some installed
module binds it. A governor approval is an option of a module that declares
no network and is anchored at `ACTION_KINDS`: the registries must declare
the action, and a binding is not required. The option id is not read.
`_action_of` is gone.

Bluesky's profile no longer turns on the ten actions nothing dispatches.
It turns on the reply and private-message approvals, which the module
binds. Mastodon's profile does the same for the reply approval. The
starter already binds `place.publish` and `place.reply`. The guides do
not list the dropped Bluesky actions.

`test_an_outward_action_needs_a_binding_and_an_approval_does_not` and
`test_profile_rules_match_the_built_in_validator`.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — the government profile keeps retention and legal holds

The table ids `privacy.retention.rules` and `privacy.legal_holds` are not
choices. The profile turns on the operations those tables served:
`privacy.retention.set`, `privacy.retention.sweep`,
`privacy.legal_holds.place`, `privacy.legal_holds.precedence`, and
`privacy.legal_holds.release`. They are back in `_GOVERNMENT_OPTIONS`.
Personal, company and corporate never listed those table ids. Their option
lists are unchanged.

`test_the_four_profiles_match_their_declared_sets` failed first: the
resolved government set did not contain the five operations.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — hand-written cryptography is refused

`crypto_problems` in the kernel follows the merge note. A file under a
`tests` directory is out of scope, and so is
`kazsocial.modules.security.adapters`. The rest refuse a three-argument `pow`,
a constant power whose exponent is 64 or more, an integer wider than 64
bits, the named hashlib and `hmac.digest` calls, and a function or class
whose name is a primitive and that both calls `int.from_bytes` and uses
bit or modular arithmetic. `hashlib.sha256` passed as a value is included,
so `hmac.new(..., hashlib.sha512)` is refused. The installed modules have
no problem. No honest file was refused, so no rule was narrowed.

`test_hand_written_cryptography_is_refused`. The check maps a line that
starts with `hand-written cryptography` to one bilingual remedy.

### Review round — a conditional check does not exempt a column

`_probe_forms` used to update one row. A private row made `token` look
forced when a public row stored ordinary words. A column is exempt only
when a validated check's text forces it on every row and Postgres refuses
plain text under that constraint's name, on every row. A length limit, a
NOT VALID check, and a check that lets one row through leave the column a
copy. The definition and the probe both have to say yes. Third 26, Codex
20 and Second 27 stay partly: this hole is closed, and each still has
another missing half.

`test_a_conditional_check_does_not_exempt_one_row` failed first: the probe
returned `{'token'}`.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — imported cryptography and a constant shift

`crypto_problems` resolves imports and aliases, so `from hashlib import
sha512`, `import hashlib as h` and `from hmac import digest` are the same
as the dotted calls. `hmac.new` with the digest `"sha512"` is refused.
SHA-256, including the string `"sha256"`, stays allowed. A constant `<<`
of 64 or more is the same field size as `2 ** n`. A directory named
`tests` exempts a file only when it is under the module. The request
window's adapter scan uses the path relative to the root it was given.
The merge note in docs/09 says the same. No installed file was refused.

`test_hand_written_cryptography_is_refused` failed first on
`sample_crypto.alias`.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — a stub the profile turns on is a notice

Nothing already said this. `examine` and `apply_profile` add a notice,
code `option_not_wired`, in English and Arabic, for every option the
profile turns on that is still a stub. The module check prints the same
notice and does not refuse the profile. Every built-in profile goes
through that path. Both guides say the capability is not in force.

`test_an_unwired_option_is_a_notice_not_a_refusal` failed first: `Notice`
had no code.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Each names its unwired options and still
reports no problems. Mastodon failed it for the same reasons, and names
its unwired options first.

### Review round — a bad permit is tried when the call does not finish

The five bad permits run after the covering call, including when that call
returns something other than done. The incomplete call is still named.

`test_a_bad_permit_is_tried_when_the_call_does_not_complete` failed first
with only "does not complete". Codex 6 is settled.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — json and bytea are copies

A json, jsonb or bytea column is a copy. A boolean is not. Second 27 is
settled. Third 26 names the conditional-check proof as well.

`test_json_and_bytea_are_content_copies`.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — no copy means no deletion handler

A network whose SQL has no text, varchar, json, jsonb or bytea column is
not asked for `on_network_deletion` or the deletion trigger. A text column
still is. Codex 20 is settled.

`test_a_network_with_no_copy_needs_no_deletion_handler` failed first with
"no on_network_deletion".

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — terms are an https page and a date

A network profile's notice needs both languages, a day and a year, and an
`https://` page. The check cannot prove the page is the platform's. Both
guides say a person confirms it. Codex 32 and Third 37 are settled.

`test_terms_need_an_https_page_and_a_date` and
`test_a_profile_that_uses_a_network_must_turn_its_option_on`.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — a network with no floors is refused

The governor refuses a network that declares no floors, as the module
check already does. A floor from a module that owns no network may still
be answered. That is the shared opt-out. Codex 4 is settled.

`test_a_network_that_declares_no_floors_is_refused` failed first: the
governor returned no decision. A declared floor with a true verdict still
allows, and a refusal keeps that floor's id.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — a record names its table in two backticks

A first line that names a table in prose or in quotation marks is refused,
and so is a column map with no table. A value type that names no table is
not a record. Codex 31 is settled.

`test_a_record_without_the_table_annotation_is_refused` failed first: the
check returned no problems.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — the five guide sentences agree

Both guides say manifests, keep the class name `Option`, say `body`
defaults to `None`, require two backticks, and say a channel declares no
network id. Codex 37 is settled. A sentence with no code remains Third 40.

`test_the_five_guide_sentences_agree`.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — SQL visibility has an unknown answer

`kazsocial_action_visibility` answers public, private, or unknown. A missing
row is unknown. The governor refuses unknown, and it refuses a stored
answer that does not match the registry. Third 14 is settled.

`test_an_unknown_sql_visibility_is_refused` failed first: a missing SQL
answer was "could not be read", and a false answer was allowed.
`test_sql_visibility_is_public_private_or_unknown` passed on Postgres.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — a sentence the check writes carries a code

A problem the check constructs has a code, Arabic and a remedy. A free
sentence stays unclassified. An unexpected exception stays a free sentence.
Third 40 is settled.

`test_a_problem_the_check_writes_carries_a_code` failed first: the checkers
still returned plain sentences.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — the intake drive stays with the other builder

Second 26 stays partly. The check's half is proved. The missing half is
the intake drive in conversations and runtime, which swallows an unexpected
exception after the signature has bound. This copy does not change those
modules.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

### Review round — isolation stays a recorded debt

Codex 24 is debt. Process-wide isolation is not built. An outside import
and a constructed permit still fail the check.

Conformance, outside conformance and the gates passed. Bluesky, Slack and
Discord passed the module check. Mastodon failed it for the same reasons.

## The whole suite

One pytest, sequential, with `KAZSOCIAL_TEST_PG_CONTAINER=kazsocial-grok-test`.
The schema loaded. 2,501 passed in 1606.34s.

The first run was 6 failed. A network profile's terms notice was not an
https page with a date. The installer test still expected a private action
to be absent from the rule payload. An outside action was not installed
before the governor read its visibility, and the company profile then
required approval for that public action. Those tests now match the rules.
The second run passed.

Bluesky, Slack and Discord passed `python -m kazsocial.testing`. Mastodon
failed it for the same nine codes.

## Where the next starts

This round is committed. The settlement table is the list. Still open here:

- Codex 24 is debt. Process-wide isolation is not built.
- Second 18 stays partly. Post-dispatch failures recorded UNKNOWN belong
  to the other builder.
- Second 26 stays partly. The intake drive in conversations and runtime
  still swallows an unexpected exception after the signature has bound.
  This copy does not change those modules.
- The other partly lines in the table were outside this round's list.

## Round after 613cccf — the check the outside modules met

23 Dec 2026, branch `grok-check`, on the combined tree. `docs/09-progress.md`
was not edited. Modules, templates and examples were not edited.

Each item failed a test first, then the check changed.

- `eaa2a77` Slack 8. Channel and network calls use the port's annotations.
  A connection is a `ChannelConnection`, a message an `OutgoingMessage`,
  a file an `OutgoingFile`, and commands a tuple of `CommandSpec`. A
  coroutine added on `ChannelPort` or `NetworkPort` is called.
  `test_every_channel_and_network_method_is_called_with_the_ports_types`.
- `6309174` and `11f165f`. The check passes the start registries, and one
  call keeps one permit, context and account when those values already
  match the port. A stub that checks a stored action can then raise
  `NotWired`.
- `0350908` Mastodon 5. `SIGNED_WEBHOOK` is asked only when intake is
  `webhook`. A polling or stream verifier that can return true is refused
  (`accepts_webhook`).
  `test_a_polling_network_is_not_asked_for_a_signed_webhook`.
- `d9f068c` Mastodon 11. A profile that leaves its own bound action off
  names the action and the option in English, Arabic and both remedies.
  `test_a_profile_that_leaves_its_bound_action_off_names_the_action_and_the_option`.
- `16b1696` Hostile webhook bodies. Verification is false and does not
  raise. An unsigned body is not parsed. After a signature that still
  verifies, a malformed body is a typed refusal or an empty read.
  `test_verification_is_false_for_a_hostile_body_and_an_unsigned_body_is_not_parsed`,
  `test_a_signed_malformed_body_is_a_typed_refusal`.
- `7d285ae` and `6c11902`. An uncovered text column is named
  `table.column`, for content deletion and for erasing the person. The
  older phrase `did not clear the copy` stays in the sentence.
  `test_an_uncovered_text_column_is_named_with_its_table`.
  `public_actions.visibility` is `code` in `tests/text_columns.toml`.
- `a18e219` The binding supplies a stand-in settings reader. It answers
  declared defaults, then the drive runs again at the strictest bound
  (the minimum, or the maximum when there is no minimum).
  `test_the_binding_supplies_declared_defaults_and_tries_the_strictest`.
- `9d993dc` An option `requires` that names a module the manifest does not
  require, and an import of another module's adapters inside a method
  (including `import_module`), are refused with the file and the line.
  `test_a_required_module_and_an_adapter_import_name_the_line`.
- `c24d564` Docker stopped is one sentence in English and Arabic. The
  module is not reported faulty. A missing image is still a problem.
  `test_a_stopped_docker_is_one_sentence_and_not_a_module_fault`.

The guides' check sections say the same for the signed webhook, hostile
bodies, the settings reader, and a stopped Docker.

### Module checks

`python -m kazsocial.testing`:

- `bluesky.network` exit 0
- `slack.channel` exit 0
- `discord.channel` exit 0
- `mastodon.network` exit 1

Mastodon's refusals are `creates_a_permit`,
`returned_instead_of_raising_notwired` (`fetch_new`, `reply`,
`send_private`), `webhook_raised` (including the repeated header), and
`no_binding` (`mastodon.reply`, `mastodon.send_private`).
`option_not_wired` lines are notices. `not_fetchresult` is no longer
among them: the stand-in reader lets `fetch_new` answer.

### The suite

Gates (`test_gates.py`, `test_kernel_gates.py`, `test_settlement_table.py`,
`test_doc_paths.py`) exit 0. `scripts/gen_catalog.py --check` exit 0.

The whole collection is 2,766 tests, in 12 parts, each with its own
Postgres container. The first pass exited 0 for paths1, paths2, repair1,
repair2 and conformance. The other parts failed. The causes that were
this round's wording were fixed, and those tests were run again: the
signed-webhook proofs (with intake `webhook`), the template checks, the
staff-channel sentence, the terms notice, the text catalogue, the named
column, and `test_organisation_settings.py` (exit 0 on
`kazsocial-grok-test`). `test_a_profile_off_is_stored_when_the_module_is_added`
failed in the parallel part and passed alone (exit 0). The parallel
`docker exec` errors in organisation settings did not repeat alone.

### Where the next starts

Codex 24 and Second 26 stay as the previous section says. Mastodon's
module still raises `NotWired` from `verify_webhook` when a header is
present, including a repeated header, and it still has no binding for
`mastodon.reply` and `mastodon.send_private`. Those are in the module.
