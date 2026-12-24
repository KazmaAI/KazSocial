# Verification of the 77 earlier findings

**Commit reviewed:** `75066980aa1fdbe526a73dfa82c4ac560f65aeee`

The settlement table overstates what has been proved. Several tests establish individual components while leaving the complete installation, approval, delivery or recovery path untested.

I reviewed the committed files, excluding `examples/discord`. I executed the 11 floor and flow-dispatch tests, the runnable guide examples in isolated Python environments in memory, and additional probes against the checker, runtime and profile functions. I did not modify the repository, install packages, start containers or apply migrations. Database findings below are based on SQL inspection. The full PostgreSQL suite remains unverified in this review.

All 77 cited test names exist. `tests/test_settlement_table.py:42–77` checks their existence, not whether their assertions establish the settlement claim.

### Reference key

| Abbreviation | Path |
|---|---|
| EN / AR | `docs/10-developer-guide.md` / `docs/10-developer-guide.ar.md` |
| K | `src/kazsocial/kernel/` |
| M | `src/kazsocial/modules/` |
| T | `src/kazsocial/testing/` |
| O | `src/kazsocial/options/gates.py` |
| N | `templates/network/kazsocial_place_network/` |
| C | `templates/channel/kazsocial_desk_channel/` |
| H | `M/runtime/services/host.py` |
| L | `M/flows/services/loop.py` |
| G | `M/governor/services/decide.py` |
| D | `M/channels/services/desk.py` |
| P | `M/profiles/services/profiles.py` |
| R | `tests/test_runtime_repair.py` |

Profile SQL references below use the migration number in `M/profiles/migrations/`.

## First review — 17 December, 37 findings

| # | Verdict | Evidence |
|---|---|---|
| 1 | **partly** | `src/kazsocial/__init__.py:40–50,84–87` constructs a registry with a database dependency. It does not construct the Host or compose the working services. `tests/test_step11_proof.py:122–141,211–260,274–300` substitutes discovery and manually constructs the composition. EN:477 claims the runtime builds the Host. |
| 2 | **settled** | O:252–272,338–354 distinguishes `NetworkFloor` from `FloorVerdict`. N/adapters/network.py:89–95 implements the corrected contract. |
| 3 | **partly** | L:50–75 supports module actions registered in both action registries. N/kinds.py:31–64 lacks the flow declaration. EN:269–276,1086–1100 omits requirements for making that path reachable. R:4280–4368 constructs its own registry and bindings. |
| 4 | **partly** | G:261–301 checks coverage and duplicates. `M/conversations/ports.py:536–553` accepts additional verdicts from non-network modules. EN:720–726 prohibits additional IDs. T/network.py:63–64 rejects an empty declaration that the governor accepts. |
| 5 | **settled** | N/adapters/network.py:31–35 and C/adapters/channel.py:30–32,94–96 refuse unwired calls before HTTP. The starter tests check request history. |
| 6 | **partly** | N/checks.py:85–102 uses `Permit.allows`. T/support.py:89–92 invokes the construction gate. T/binding.py:344–416 skips the invalid-permit exercises when the covered call fails to complete and does not establish that refusal preceded HTTP. |
| 7 | **settled** | N/adapters/network.py:60–63 denies the unimplemented floor, including for well-formed proposals. |
| 8 | **settled** | D:151–159,333–342 uses `PostgresChannelLinks`. `M/channels/adapters/store_postgres.py:94–195` implements issue, consumption, expiry and attempt handling. |
| 9 | **settled** | D:87–114,310–329,414–422 resolves the installed channel and its capabilities. C/kinds.py:16–19 supplies channel declarations. |
| 10 | **settled** | EN:136–183,834–861 and the corresponding Arabic sections demonstrate registration, tenant, writer, supplied inputs and reset consequences. `tests/test_doc_paths.py:94–106` executes the examples. |
| 11 | **not settled** | N/profiles/place.profile.toml:11–27 adds the supporting modules and model. The default reply path still cannot dispatch. The shared reply option is absent, the adapter only binds `place.reply`, and that action is absent from `FLOW_ACTIONS`. I reproduced all three conditions. `tests/test_module_template.py:433–451` checks profile structure without delivering a reply. |
| 12 | **partly** | `M/storage/adapters/tenant_routes.py:34–72` and D:214–231 implement routing and secret resolution. `M/security/adapters/vault.py:19–23` and `M/channels/adapters/store_postgres.py:44–62` leave necessary production operations unwired. The proof supplies its own vault and connection. |
| 13 | **settled** | N/http_call.py:43–44 and C/http_call.py:43–44 guard demonstration execution. Importing the starters no longer starts an event loop. |
| 14 | **settled** | O:652–656 rejects `NotWired` from pure methods. |
| 15 | **settled** | EN:1086–1089 documents method-level `Status.WIRED`. O:411–417,620–679 exercises wired methods and rejects `NotWired`. Wider behavioural gaps remain under Second 26. |
| 16 | **settled** | P:363–380 and `0007_add_module.sql:34–55` distinguish email and token validation. `tests/test_schema_postgres.py:4267` covers the SQL case. |
| 17 | **settled** | `scripts/new_module.py:53–57` gives the two kinds distinct defaults. EN:64–65 and AR:57–60 use independent prefixes. `tests/test_module_template.py:913–960` checks coexistence. |
| 18 | **settled** | T/check.py:1230–1243,1288–1299 retains the installed set for comparison. T/network.py:139–148 compares UUID declarations against it. |
| 19 | **settled** | T/deletion.py:317–334 generates fresh identifiers. T/check.py:876–896 separates the network fixtures. The cited single-template test is weaker evidence than `tests/test_deletion_proof.py:250` onward. |
| 20 | **partly** | T/check.py:780–873 supports declared fixture values. T/deletion.py:203–220,313–334 still assumes particular identifiers and clones columns. T/network.py:50–57 unconditionally requires a deletion handler and trigger, including for a module keeping no content copy. |
| 21 | **partly** | T/deletion.py:334–394 adds controls, restoration and active-tombstone inserts. It accepts arbitrary insertion errors and normally changes `kind` and `lifted_at` together. The successful path does not independently establish kind-only handling. |
| 22 | **settled** | N/migrations/0001_notes.sql:49–69,77–97 scopes deletion to content and serializes note writes against tombstones. |
| 23 | **partly** | T/check.py:935–999 exercises reads and writes. Its updates assign `tenant_id` to itself. It never attempts to move a visible row to another tenant, and the insert probe accepts any `42501` refusal. |
| 24 | **partly** | T/check.py:1246–1250, `M/security/adapters/isolate.py:71–73` and T/support.py:87–97 provide selected runtime and source checks. They do not establish process-wide isolation, journal use, consent or correct secret handling. The recorded debt remains. |
| 25 | **settled** | T/check.py:572–604,1105–1119,1136 uses a unique database container name and tracks ownership for cleanup. |
| 26 | **partly** | EN:457–478, AR:421–438 and H:170–242 describe and implement most of intake. The guide omits the actual composition, describes running matching flows while L:212 selects the first, and supplies an incompatible account identifier in the walkthrough. |
| 27 | **partly** | EN:988–1009 and L:967–1056 describe and check shared private sends. Automatic drafting loses the conversation ID, and module-defined private actions avoid several checks. |
| 28 | **partly** | EN:338–341,668–670 permits continuing uncertainty. H:104 and `M/flows/adapters/flow_sql.py:287–308` perform the conversion. Both guides omit the journal's `Reconciliation` contract in `M/effects/ports.py:96–112`. |
| 29 | **settled** | N/options.py:28–33, N/kinds.py:31–39,61–64 and N/adapters/network.py:45–58 agree on public reply and supported capabilities. The separate flow-binding problem remains under Codex 11. |
| 30 | **settled** | T/check.py:487–498 and T/channel.py:43–71 handle dual-port implementations and reject forbidden network declarations. |
| 31 | **partly** | T/support.py:171–194,210–233 checks several structural requirements. A network at layer 7 passed my check. Parameter kinds, changed default values and missing record annotations also remain incompletely checked. The recorded debt is broader than stated. |
| 32 | **partly** | T/profiles.py:112–172,252–261,389–404 adds profile and action checks. I obtained a clean result with floors and tables enabled, with the network option absent, and with an action the adapter cannot dispatch. Platform-term provenance is also unproved. |
| 33 | **settled** | `scripts/new_module.py:28–37,60–91,104–128,146–161` addresses the reported identifier, title, rewriting and generated-file cases. |
| 34 | **settled** | C/adapters/channel.py:34 supplies the optional argument. C/simulator.py:28–45 issues independent codes and consumes them. |
| 35 | **partly** | EN:111–134,185–204 adds installation, testing and wheel instructions. `tests/test_module_template.py:183–202` performs a separate clean installation. The guide's own commands reuse the environment and omit the build prerequisites required by its `--no-build-isolation` invocation. |
| 36 | **settled** | The original ambiguities are addressed at EN:41–42,416–422,636–659,1318–1322 and the revised tombstone description. The later staff-verifier contradiction is covered under Second 36. |
| 37 | **partly** | The five original translation discrepancies are corrected, including AR:19,228,292–293,315,1281. All 27 corresponding code fences match. T/check.py:163,443,466–476 still misclassifies or falls back for ordinary problems. A missing profile reproduced the Arabic fallback. |

## Second review — 18 December, 40 findings

| # | Verdict | Evidence |
|---|---|---|
| 1 | **partly** | L:173–244 respects draft-only flows and private visibility. L:925–965 rejects every nonempty subject and tests only whether a circuit exists. The claim that every condition is evaluated is false. |
| 2 | **partly** | G:89–103,846–869 and L:449–450 bind normal approval delivery. L:552–575 omits the same check during recovery. I reproduced a version 1 permit reaching delivery with version 2 text. |
| 3 | **partly** | `M/flows/migrations/0002_claim_delivery.sql:31–70` makes normal claiming atomic. L:388–390,717–727 and `M/flows/adapters/flow_sql.py:198–224` permit a failed preflight to release another worker's in-flight slot. |
| 4 | **partly** | H:116–133, D:239–261 and G:386–409 implement operational checks. A removal during an awaited fetch, webhook or card operation can still leave work proceeding against the old state. |
| 5 | **settled** | G:270–301 and `M/conversations/ports.py:503–515` enforce the verdict type and literal boolean. The floor-shape tests passed. |
| 6 | **settled** | `M/conversations/adapters/store_sql.py:240–267` preserves existing privacy and staff-managed person fields. H:237–240 checks restrictions and opt-outs. |
| 7 | **settled** | D:198–209,294–323 uses the effect journal and request-and-link key. The stop check runs before opening the request and through journal execution. R:940,1153 exercises the covered cases. |
| 8 | **settled** | `M/channels/adapters/store_postgres.py:154–168` consumes an eligible code through a conditional update. |
| 9 | **settled** | `M/governor/migrations/0008_policy_scope.sql:27–87` and G:612 resolve policy scope against the account and workspace. A separate problem remains in whether a policy is consulted at all. |
| 10 | **settled** | D:204–209,394–406 and `M/governor/migrations/0009_review_recipients.sql:10–16` check reviewer eligibility before disclosure. |
| 11 | **settled** | D:359–390 and `M/channels/migrations/0004_card_link.sql:22–35` bind the card decision to the issuing link. |
| 12 | **partly** | L:454–467 distinguishes refused, unknown and done runs. G:857 sets `executed_at` while claiming, before sending. G:663–669 later attempts to set the same field. R:1797–1806 observes a callback rather than the persisted execution state. |
| 13 | **partly** | D:181–186 and L:474–540 provide completion processing. L:692–709 exposes the card before storing the waiting run. L:549–551 can consequently treat an early completion as processed. |
| 14 | **partly** | H:182–195 and L:975–1055 support correct manual private addressing. L:232–235,907–910 omits the thread when drafting automatically. Module-specific private actions lack equivalent checks. |
| 15 | **partly** | `M/conversations/adapters/store_sql.py:584–626` persists work and cursor together. H:203–225 releases failures, but retry depends upon subsequent intake. The claim and completion operations at store_sql.py:630–659,685–693 lack a worker ownership token. |
| 16 | **partly** | `M/conversations/adapters/store_sql.py:296–309,511–533,665–683` implements expiry, reading and cleanup. `M/conversations/services/private.py:92–94` exposes cleanup. The cited tests invoke it directly. I found no runtime scheduling of that cleanup. |
| 17 | **partly** | H:81–105 checks the account, network, effect and completed status. `M/effects/migrations/0003_reconcile_journal.sql:23–56` still permits reconciliation of a live running effect. The Host also does not establish the effect's network ownership by kind. |
| 18 | **partly** | L:719–727,1147–1169 catches missing bindings before journaling. It does not establish method callability or wired status. L:755–764 also treats certain failures after dispatch as definitive refusals. |
| 19 | **settled** | P:772–817 selects a shipped profile and resolves inheritance. `0009_module_catalog.sql:173–225` checks the selected profile. `tests/test_profiles.py:741–817` covers the earlier substitution. |
| 20 | **partly** | `0009_module_catalog.sql:132–225,237–265` verifies ownership, dependencies and root-profile inputs. It accepts additional installed modules in the caller's list without resolving their individual input requirements. `0012_unresolved_origin.sql:273–300` enables that list. |
| 21 | **settled** | P:1130–1137 and `0008_module_return.sql:47–48` record deliberate option choices and clear restoration state. |
| 22 | **partly** | P:890–915,974–1023 computes a proposed return value before the database operation. I reproduced a restored nondefault option appearing in the first result and disappearing from the repeated result while remaining enabled. |
| 23 | **partly** | `0011_profile_lock.sql:208–209,260–261` and `0012_unresolved_origin.sql:137–139` serialize lifecycle operations. P:1141–1161 and `0004_rule_install.sql:217–222` still allow a deliberate enable without a dependency check under that lock. |
| 24 | **settled** | `0012_unresolved_origin.sql:46–70,112–119` preserves unresolved historical choices. P:906–914 surfaces them. `tests/test_schema_postgres.py:5459–5556` covers the transition. |
| 25 | **partly** | T/binding.py:143–154,203–215,231–252 builds and exercises the registry. A network with zero bindings and a network with incompatible same-arity roles both passed my checks. The cited `tests/test_conformance.py:17–21` exercises built-ins. |
| 26 | **partly** | O:548–601,652–679 checks negative webhook cases and `NotWired`. T/binding.py:344–367 suppresses other failures. A wired card sender returning `None`, an always-false verifier and a broken platform-specific reply passed my probes. |
| 27 | **partly** | T/check.py:876–896 separates network accounts. T/deletion.py:130–146,324–371 exempts columns by naming and foreign keys, omits some content representations, and accepts arbitrary insert failures. |
| 28 | **settled** | N/migrations/0001_notes.sql:49–97 differentiates subjects and synchronizes writers. `tests/test_schema_postgres.py:5713,5792–5800` contains the subject and concurrent-write cases. |
| 29 | **settled** | P:815 and `0012_unresolved_origin.sql:301–311` preserve declared off choices for absent options. |
| 30 | **settled** | P:1295–1302, `0007_add_module.sql:44–71` and `0009_module_catalog.sql:42–45` enforce token choices and integer type for the reported cases. |
| 31 | **settled** | P:1000–1004 limits the inherited governor settings to network additions. `tests/test_profiles.py:631` covers the independent-module case. |
| 32 | **partly** | H:148–194 validates individual items while writing the batch. A valid first item followed by a wrong-account item caused person and thread writes before refusal. R:3837–3849 supplies a single invalid item. |
| 33 | **settled** | `M/conversations/adapters/store_sql.py:201–211,263–264` and `M/conversations/migrations/0007_handle_tombstone.sql:12–32` prevent restoration of a deleted person's handle history. |
| 34 | **settled** | D:124–133,333–342 and `M/channels/adapters/store_postgres.py:164–195,214–228` implement scoped recipient retrieval, bounded attempts and clearing. The parsing defect below is distinct. |
| 35 | **settled** | D:33–84,172–178,311–319 localizes cards and handles textual decisions. R:4086,4116 exercises both paths. |
| 36 | **partly** | EN:424–433 and AR:391–402 give the pure-method matrix. EN:1290–1295 and AR:1211–1215 still instruct a staff-channel verifier to raise `NotWired` after required headers are present. `tests/test_doc_paths.py:119–144` checks selected phrases. |
| 37 | **settled** | EN:64–71,256–260,446–455 and AR:63–65,232–236,412–419 correct the original prefix, setting and intake descriptions. The settlement's cited Arabic diagnostic test is unrelated. `tests/test_module_template.py:913–960` is the relevant pairing test. |
| 38 | **partly** | EN:1086–1183 and AR:1008–1107 explain more of the transition. The examples construct local subclasses and registries. They never install that implementation, apply its profile and deliver through the Host. `tests/test_doc_paths.py:94–106` executes definitions without invoking the walkthrough functions. |
| 39 | **settled** | T/support.py:219–221 reads packaged `DECIDED` metadata and the module's own decision document. `tests/test_module_template.py:969,995` covers the packaged metadata and independent declaration. |
| 40 | **partly** | T/check.py:658–684,1171 inventories only `public` tables. Another schema remains invisible to that inventory. The cited migration loading test does not establish catalogue completeness. |

---

# New findings

The following are concrete failure paths beyond the cases established by the earlier settlement tests. Severity reflects the consequence on a running organisation.

## Critical

### 1. [runtime] Approval recovery can deliver an unapproved revision

**L:549–575,1255–1268 · G:184–238,846–869**

Normal delivery validates the permit against the exact draft version and digest. Recovery loads the latest draft version, constructs a key from that version, obtains a permit for an earlier claimed decision and calls `_deliver` without `_require_bound_permit`.

**Failure.** A reviewer approves version 1. The worker claims the approval and stops before inserting the journal row. Someone creates version 2. Recovery obtains the version 1 permit and passes version 2 to delivery. I reproduced this combination at the delivery boundary.

**Fix.** Recover the immutable version from the claimed decision. Derive the idempotency key from that same decision. Require the full permit binding check in the common delivery function. Refuse superseded or inconsistent revisions.

### 2. [runtime] A private draft can be submitted as a public reply to a different interaction

**L:249–264,342–356,975–983**

`reply_now` independently retrieves an interaction and a draft. The public path does not establish that the draft belongs to that account, action and interaction. The addressing checks exist only in the shared private path.

**Failure.** A private draft created for account A is supplied with a public interaction from account B. The proposal uses B's account and A's text. My probe reached permit issuance with that combination.

**Fix.** Validate the draft's account, action, reply target, conversation, eligible state and selected version before constructing every proposal. Repeat the binding check immediately before delivery.

### 3. [runtime] A flow requiring a named approval policy can send automatically

**`M/flows/ports.py:50–54,91–104` · L:357–359,692–695 · G:538–568**

The flow carries `FlowApproval.POLICY` and `approval_policy_id`. The policy ID is passed to the desk only after the governor independently decides `ASK`. The send path never uses the flow's approval mode to require review.

**Failure.** An organisation allows automatic public posts generally but requires its legal team to approve one flow. The governor returns `ALLOW`, and that flow proceeds directly to a permit. I reproduced the path with a policy-required flow.

**Fix.** Include the flow's approval requirement and policy in the governor decision. Require a matching approved request whenever the flow requires one, including for eligible private actions.

### 4. [runtime] Module-defined private actions bypass shared private-message eligibility

**L:343–350,431–436,745–748,791–800,1077–1102**

The visibility guard recognizes `PRIVATE_ACTIONS`. Private eligibility, use classification, template selection and final checks recognize only the literal `conversations.send_private`.

**Failure.** A new platform declares `river.send_note` private and binds it to a conversation. A private interaction can enter this flow without the shared closed-window and approved-template checks. The governor receives a mention use rather than a private-message use.

**Fix.** Resolve the action's semantics once from the registry. Use that result for eligibility, governor use, addressing, template handling, approval and final delivery.

### 5. [runtime] A timeout after sending can be recorded as a definitive refusal

**L:750–764,388–390 · `M/security/adapters/http.py:198–217`**

After calling the adapter, the flow converts `ConfigError` into a failed publication and `Outcome.REFUSED`. The supplied HTTP transport uses that exception for timeouts, oversized responses and connection failures, including failures while reading a response.

**Failure.** A platform accepts a post and its response times out. An adapter propagates the transport exception. KazSocial records a refusal and releases the answer slot. A subsequent revision can publish another answer.

**Fix.** Distinguish proven pre-dispatch errors from failures after dispatch begins. Preserve `UNKNOWN` whenever transmission or acceptance cannot be excluded. Require reconciliation before releasing the claim.

### 6. [runtime] Reconciliation can invalidate a delivery that is still running

**H:95–105 · `M/effects/migrations/0003_reconcile_journal.sql:23–56` · `M/flows/migrations/0003_reconcile_effect.sql:82–111` · `M/effects/adapters/journal_sql.py:97–100`**

`Host.settle` permits immediate reconciliation of any pending or running effect. The database accepts the result without establishing that the original sender has expired or relinquished ownership.

**Failure.** A slow publication is still in progress. Reconciliation cannot yet find it and records absence. The answer is released. The original request subsequently succeeds, while a replacement answer has become eligible.

**Fix.** Require an expired delivery lease or an explicit unknown outcome. Serialize reconciliation against completion using an ownership token and conditional state transition. Preserve the slot until the original worker can no longer complete.

### 7. [runtime] A failed preflight can release another worker's delivery claim

**L:374–390,717–727 · `M/flows/adapters/flow_sql.py:198–224` · `M/flows/migrations/0002_claim_delivery.sql:31–70`**

`_deliver` can return a refusal without claiming an answer. Its caller nevertheless releases an answer by account and post key. `release_answer` checks associated runs without establishing ownership of the effect.

**Failure.** Worker A has claimed the journal and answer and is awaiting the platform. Worker B fails its final gate before claiming anything. A has not stored its completed run yet. B can delete A's answer slot, allowing another delivery key for the interaction.

**Fix.** Return explicit claim ownership from delivery. Release only an answer owned by the refusing effect, through a conditional transaction that also checks journal state.

### 8. [profiles] An upgrade can leave an already-enabled option operational after it becomes held

**`0012_unresolved_origin.sql:82–119` · `0007_add_module.sql:94–112` · `0004_rule_install.sql:183–208` · `M/profiles/ports.py:258–272`**

Rule installation replaces the global lock catalogue. The option guard checks future writes. The enabled-option read accepts an existing enabled row without excluding newly held IDs.

**Failure.** Version 1 permits a network operation. Version 2 places it on hold pending revised platform terms. An organisation that enabled it under version 1 can continue passing the operational check after installing version 2.

**Fix.** Reconcile existing choices when installing new rules. Make the read path reject held IDs independently of stored choices. Refuse startup if the new catalogue cannot be reconciled consistently.

## High

### 9. [runtime] The effect journal does not enforce its declared permit requirement

**`M/effects/permit.py:13–15` · `M/effects/services/service.py:112–146`**

`needs_permit` defines which kinds require a permit before execution. There is no production caller of that function in `src`. `EffectService.perform` accepts an intent and an arbitrary action callback, checks the stop switch, claims the journal and executes the callback.

**Failure.** A new module integrates an outward operation directly with the effect service. The journal accepts the network effect without possessing or validating a governor permit.

**Fix.** Enforce the requirement at the effect execution boundary. Require a bound permit for applicable kinds and validate it before claiming or executing the action. Preserve the existing stop-switch ordering and explicit exemptions.

### 10. [runtime] Every approval card is opened for `conversations.reply`

**D:188–203,281–292 · G:89–103 · L:424–448**

The desk discards the decision and constructs a fresh proposal with a hardcoded action.

**Failure.** A module's `place.publish` requires review. The desk opens a reply request. After approval, the governor searches for an approved `place.publish` request and cannot match it. My desk probe captured the incorrect action.

**Fix.** Pass the original proposal or immutable decision binding into the opener. Preserve the action, account, subject, draft version and digest. Include the actual operation in the review card.

### 11. [runtime] An approval can arrive before its waiting flow exists

**L:492–497,533–551,692–709 · D:203–209**

The card is opened and sent before the waiting run is persisted. Completion processing treats an absent waiting run as a successfully handled event.

**Failure.** A reviewer immediately approves a card, or another worker processes the completion while the original worker is still sending cards. The completion is marked dispatched. The waiting run is then inserted and remains waiting.

**Fix.** Persist the request, waiting run and card-delivery work before exposing the card. Correlate completion to the exact request and version. Keep unmatched completions pending until their corresponding state is known.

### 12. [runtime] Automatic private replies lose their conversation ID

**H:182–195 · L:232–235,907–910,982–983**

The Host stores a conversation on the interaction. Both automatic draft constructors omit it. The subsequent private-send check requires equality.

**Failure.** A platform delivers a private message in a real thread. Its automatic reply creates a draft with `conversation_id=None`. The private validation rejects the flow before the governor. I reproduced this refusal.

**Fix.** Copy the interaction's conversation ID into eligible automatic drafts and retained private drafts. Exercise the complete receive-to-send path using a thread ID different from the author's ID.

### 13. [runtime] The intake contract cannot supply a platform's reply-window expiry

**`M/conversations/ports.py:303,585–598` · H:182–188 · L:996–1056 · R:2793–2804**

`Conversation` can store `reply_window_ends_at`. `ReceivedInteraction` provides no corresponding value, and the Host creates conversations without it. The private-window test supplies previously prepared state.

**Failure.** A new network's inbound message opens a 24-hour reply window. Its adapter cannot convey that expiry through the documented intake operation. The private eligibility decision lacks the platform's actual window.

**Fix.** Provide a supported way to obtain authoritative conversation eligibility during intake. Persist it with the thread and demonstrate both open and expired windows through the Host.

### 14. [runtime] An undeclared action can receive different visibility decisions at different gates

**L:1086–1102 · G:538–552 · `0004_rule_install.sql:172–180` · T/support.py:56–63 · K/registry.py:229–259**

The flow treats actions lacking a positive private declaration as public. The governor's SQL predicate returns false whenever the action is absent from `public_actions`. The checker detects some missing declarations, but startup does not enforce the same classification invariant.

**Failure.** An installed module registers a dispatchable action and omits its visibility declaration. Public intake reaches the action. The governor can skip public approval because the action is absent from the public table.

**Fix.** Require exactly one visibility classification for every executable action at registry construction. Represent unknown visibility separately in SQL and refuse it in the governor.

### 15. [runtime] A mutable desk connection can change between verification and use

**D:147,161–181,307–320,333–361**

The desk stores one mutable `connection`. It captures a connection when verifying an inbound request, then reads `self.connection` again while handling links, decisions or card delivery after asynchronous operations.

**Failure.** A process reuses a desk for two connections. While one request is awaiting verification or database access, another operation selects a different connection. Subsequent handling or sending can use the wrong connection and adapter.

**Fix.** Bind the desk immutably to one connection, or pass a resolved connection through every operation. Revalidate connection status before the outward call and reject links belonging to another connection.

### 16. [runtime] Pending work can process content after a network deletion

**H:231–242 · `M/conversations/migrations/0001_conversations.sql:872–899` · L:204–230,791–811**

The deletion trigger clears interaction text and records deletion. The pending-work handler checks earlier runs, restrictions and tags without checking the interaction's deletion state. The final send checks do not explicitly establish that the source interaction still exists on the network.

**Failure.** Intake commits a message. The network deletes it before the worker processes the pending row. The worker can still draft against the cleared interaction or send a previously prepared answer to the deleted content.

**Fix.** Cancel or resolve pending work when deletion occurs. Check the interaction's tombstone before drafting, opening approval and dispatching.

### 17. [runtime] A disabled module can finish intake and initiate new work

**H:40–49,62–70,170–201,231–242 · D:198–209,307–320**

Operational checks precede potentially long network calls. The Host accepts and processes returned data without another operational check. The desk also checks eligibility before an entire sequence of card deliveries.

**Failure.** An administrator removes a platform during polling. The outstanding fetch returns afterwards. The Host stores people and conversations and starts drafting. A card sequence can likewise continue after a connection is disabled.

**Fix.** Recheck the relevant module, option and connection before committing intake, handing work to a flow and executing each card send. Use a configuration generation or equivalent transactional check where concurrent removal matters.

### 18. [runtime] A webhook request can initiate unrelated delivery before verification

**H:52–66,109–114 · L:474–540**

`Host.webhook` calls `_resume_waiting` before checking the network mode, operational state or webhook signature.

**Failure.** An invalid incoming webhook invokes the approval completion machinery. Pending approved work can be dispatched even though the webhook itself fails verification.

**Fix.** Move general completion processing into an independently scheduled worker. Keep webhook processing behind successful authentication and operational checks.

### 19. [runtime] A channel card can be reconciled through a social-network adapter

**D:294–305 · H:72–105 · `M/effects/services/service.py:157–166`**

Card effects use the social account ID as their target. The Host selects the reconciliation adapter from that account without checking whether the effect kind belongs to that network.

**Failure.** A channel card times out. An operator requests settlement using the corresponding social account. The Host asks the social-network adapter about a staff-channel operation. An absence response can be recorded against the wrong external system.

**Fix.** Persist and verify the effect owner, adapter kind and connection. Dispatch reconciliation through the owning adapter and reject incompatible requests before consulting any external service.

### 20. [profiles] SQL can enable an additional module without satisfying its required inputs

**`0009_module_catalog.sql:132–225` · `0012_unresolved_origin.sql:155–165,273–300`**

The catalogue check validates dependencies across the supplied module list and resolves required profile inputs for the named root module. The write enables every module in that list.

**Failure.** An addition names module A and includes independent module B. B is installed and its dependencies are present, but B's own required organisational input is missing. The root validation can succeed and enable both.

**Fix.** Compute the permitted closure from the selected profile and catalogue inside SQL. Require a valid profile and its inputs for each independently added module, or reject unrelated entries.

### 21. [profiles] Deliberate module enabling can leave a required dependency disabled

**P:1141–1161 · `0004_rule_install.sql:211–224` · `0011_profile_lock.sql:202–229`**

`module_choice_sql` computes its requirement decision from the caller's set of enabled modules. The database guard returns immediately when enabling an existing module. The tenant lock does not refresh the earlier dependency decision.

**Failure.** One operation prepares to enable a network while its dependency is present. Another removes that dependency first. The prepared enable then obtains the lock and writes an invalid module combination.

**Fix.** Validate the full dependency closure inside the locked database operation for every enable route. Apply the same invariant to direct choices and lifecycle functions.

### 22. [check] A plugin can claim another module's action and pass the named check

**T/support.py:77–86 · K/registry.py:211–219 · G:400–405**

The checker filters `action_option_problems` by the selected module's diagnostic prefix. An ownership collision can be reported under the original action owner's module.

**Failure.** I added an option in the network starter claiming `conversations.reply`. The network checker returned no problems. The kernel reported the collision against `conversations`, and action-option resolution returned no usable owner.

**Fix.** Retain conflicts involving either participant. Have registry diagnostics carry structured owner and claimant IDs, and run the same whole-registry acceptance validation used at startup.

### 23. [check] An advertised action can have no binding or an incorrectly addressed binding

**T/binding.py:143–154,203–215,231–252 · `M/flows/services/dispatch.py:26–38`**

The check validates the bindings it encounters without establishing complete coverage. Argument count does not prove role semantics.

**Failure.** Both of these configurations passed my Python checks.

- An empty `ACTION_METHODS`.
- A reply bound to `person` and a publish bound to `external`.

The reply receives an external user ID where the port requires a post ID. The publish receives an external identifier where it requires outgoing content.

**Fix.** Verify coverage from declared capabilities and executable actions to bindings. Validate each method's supported role and argument semantics using distinct account, post, person, conversation and content fixtures.

### 24. [check] A wired method can fail every real invocation while passing conformance

**T/binding.py:315–367 · O:499–513,620–679 · T/channel.py:98–109**

The runtime exercise suppresses broad exceptions and skips subsequent assertions when a covered call fails. Other probes use synthetic shared actions and simplified connection arguments.

**Failure.** A wired reply implementation that raises for its actual `place.reply` action passed. A wired channel `send_card` returning `None` also passed. D:317–320 subsequently requires a sent-message object with `external_id`.

**Fix.** For each wired method require a successful representative invocation, an exact port result type and simulator-observable behaviour. Treat unexpected exceptions as failures with the action and method identified.

### 25. [check] An implementation that rejects every valid webhook passes

**O:548–601 · T/binding.py:313–331 · H:65–70 · D:170–181**

The verification exercises establish rejection of selected invalid inputs. They do not require acceptance of a valid signed request or correct parsing after acceptance.

**Failure.** I supplied a wired verifier returning `False` for all requests. The checker accepted it. The installed webhook channel cannot receive a link or an approval decision.

**Fix.** Require a module-owned signed fixture with known secret, body and time. Exercise acceptance, altered body, wrong secret, stale timestamp and the expected parsed event. Require an actual boolean result at runtime.

### 26. [check] The deletion proof can mistake an unrelated database error for protection

**T/deletion.py:130–146,362–371,385–393**

The active-tombstone insert clones an existing row and catches any `RuntimeError`. The proof also skips every column ending in `_ref` and all foreign-key columns. The final kind test changes two fields together.

**Failure.** A table has an independently unique reference. Cloning the control violates that constraint before the deletion rule is exercised. The check accepts the error. A content copy stored in a text field called `message_ref` is never tested.

**Fix.** Construct an insert that succeeds without a tombstone, repeat it under deletion and classify the specific refusal. Require evidence for exempt columns. Test a kind-only change independently, with another account holding the same external ID as a control.

### 27. [check] The row-security proof misses tenant reassignment

**T/check.py:944–988**

The update probe tests which rows are visible to an updater. It never changes a visible row's tenant. The insert probe accepts an error class also used for other permission failures.

**Failure.** A policy restricts which rows a tenant can select for update but permits the resulting row to have another tenant ID. Every current update probe can pass.

**Fix.** Attempt a tenant reassignment using a visible owned row and verify both tenants' resulting views. Establish a successful same-tenant insert using the probe role. Verify row-security enablement and forced status from the catalogue.

## Significant

### 28. [starter] The generated network's action declarations cannot exercise either documented reply route

**N/kinds.py:31–64 · N/profiles/place.profile.toml:11–27 · L:44–75 · G:400–405**

The starter enables platform-specific reply and publish actions. It provides no corresponding flow declarations and no binding for the shared reply action.

**Failure.** A developer implements `reply`, marks it wired, implements the floor and installs the supplied profile. `flows.answer` resolves to an unbound shared action. Selecting `place.reply` directly fails flow-action resolution. Both failures reproduced against the starter registry.

**Fix.** Supply one internally consistent route from flow declaration through option, approval, governor and adapter binding. Add an acceptance test using the generated package and its unmodified profile, with a simulated successful delivery.

### 29. [guide] The worked intake example uses the internal account UUID as the platform account ID

**EN:1120–1129 · AR:1042–1051 · H:148–152 · `templates/network/tests/test_module.py:161`**

The example sets `external_account_id=str(account_id)`. The Host compares that field with `ConnectedAccount.external_id`. The argument passed to `fetch_new` is the internal account identifier.

**Failure.** A connected account has internal UUID `a…` and external platform ID `12345`. The example produces a valid-looking batch that the Host refuses. The example also regenerates identifiers from enumeration on every fetch.

**Fix.** Resolve the platform account identifier explicitly. Give simulated events stable platform IDs and implement cursor advancement. Execute the example through `Host.poll` with deliberately different internal and external IDs.

### 30. [guide] Neither guide gives a deployable runtime composition

**EN:457–478,1086–1183 · AR:421–438,1008–1107 · `src/kazsocial/__init__.py:40–50,84–87` · `tests/test_step11_proof.py:211–300`**

The guides describe a runtime-created Host and demonstrate locally constructed simulator subclasses. The public startup function builds adapters with a database dependency. The integration proof manually supplies the remaining services.

**Failure.** An external developer installs the wheel, applies the profile and calls `start`. They still need to discover how to provide the HTTP client, vault, account store, governor, effects, approval desk, drafting service, Host and completion processing.

**Fix.** Publish a supported composition entry point and its dependency contract. Make both guides execute an installed module through that entry point. Include the required ongoing workers and connection configuration.

### 31. [guide] The staff-channel instructions still contradict the pure-method contract

**EN:424–433,1290–1295 · AR:391–402,1211–1215 · O:652–656**

The staff section tells developers that the port method raises `NotWired` after the secret and required headers arrive. The earlier matrix and checker require pure verification methods to answer.

**Failure.** Following the staff section produces a verifier that fails conformance on a request with the expected headers.

**Fix.** Require `False` for unverifiable input and a valid boolean decision for verified input. Reserve `NotWired` for eligible outward stub methods. Test the relevant guidance as a complete example in both languages.

### 32. [runtime] A recognized `/link` command redeems the wrong string

**D:124–133,172–180,333–342 · `M/channels/adapters/store_postgres.py:121–125`**

`is_link_request` recognizes the command and extracts its argument for validation. `_link` then passes the entire original message text to `redeem_code`. Command-only parsed events with empty text never reach that branch.

**Failure.** A user sends `/link abcd1234`. The desk counts an attempt and hashes `/link abcd1234` instead of the issued code. Repeated attempts exhaust the linking window.

**Fix.** Parse the message once into a validated code. Use that value for both attempt accounting and redemption. Cover raw text, command arguments and command-only events.

### 33. [runtime] A subject-scoped flow never matches, and circuit scope does not establish applicability

**L:925–965 · G:303–319**

Every nonempty `flow.subject` returns false. Circuit matching accepts the existence of an unarchived circuit with the requested ID without proving that it governs the current use.

**Failure.** An organisation creates a subject-specific support flow. It silently receives no work. Another flow scoped to a particular circuit can match an interaction governed by a different circuit.

**Fix.** Evaluate subject policy and the effective circuit through their owning services. Refuse unsupported conditions when creating a flow until an evaluator exists.

### 34. [runtime] Failed webhook work can remain pending indefinitely

**H:47–49,65–70,203–225 · `M/conversations/adapters/store_sql.py:630–659,685–693`**

The Host drains work following intake. A failed row is released and excluded for that pass. The reviewed runtime provides no independent retry loop for an idle webhook account, and claim completion does not carry worker ownership.

**Failure.** The final webhook of the day commits successfully. Drafting temporarily fails. The account receives no further messages, so the pending row is never retried. A slow expired worker can also interfere with a later claimant.

**Fix.** Schedule pending work independently of incoming traffic. Use bounded retry delays, claim tokens, lease renewal and conditional completion.

### 35. [runtime] Mixed intake batches leave partial writes and accept foreign platform kinds

**H:148–195 · `M/conversations/adapters/store_sql.py:555–626`**

The Host validates an item and immediately observes its person and conversation before validating the next item. The kind check establishes global registration without establishing that the kind is shared or belongs to the account's network.

**Failure.** I supplied a valid first item and a wrong-account second item. The observed calls before refusal were `person` and `thread`. An adapter can also return a kind registered exclusively by another platform.

**Fix.** Validate the complete batch first, including kind ownership. Persist people, conversations, interactions, pending work and cursor through one transactional intake operation.

### 36. [profiles] `add_module` reports a computed proposal instead of committed effective state

**P:890–915,974–1023 · `0012_unresolved_origin.sql:276–311`**

The returned `Resolved` object is assembled before the SQL writer executes. `_effective_options` adds removal-off rows being restored, while already-enabled nondefault options are absent from subsequent resolutions.

**Failure.** An organisation previously enabled `place.mention` independently of its profile. Removing and adding the module restores it. The first addition reports it. Repeating the addition omits it from the result even though the database keeps it enabled. I reproduced the difference with controlled origin rows.

**Fix.** Return effective state from the locked SQL operation or read it back in the same transaction. Define the result consistently for existing, newly enabled, restored, deliberately disabled and unresolved choices.

### 37. [check] Profile success does not establish that a network can operate

**T/profiles.py:112–172,252–261,389–404 · N/kinds.py:41–46 · P:1005–1014**

The validators establish the presence of an action without proving that the selected network can execute it. They also fail to reject certain floor and table selections.

**Failure.** Both the module checker and profile examiner accepted these option sets in my probes.

- `place.reply`, `place.floor.one_rule`, `place.table.notes`, with the network option absent.
- `place.network`, `conversations.approval.reply`, with no compatible bound action.

The first conflicts with the profile rules. The second supplies no working platform reply path.

**Fix.** Validate the resolved profile against the installed network's owning option, executable action bindings and dependencies. Exclude floor and table declarations from ordinary choices. Require structured platform-term evidence where the guide promises that check.

### 38. [check] Tables outside `public` remain invisible to the migration inventory

**T/check.py:658–684,1171 · K/gates.py:420–430**

`_catalogue` selects only `pg_tables` entries in the `public` schema. The source-level table gate is an additional textual check and cannot establish the complete final relation inventory.

**Failure.** A module creates a table in a separate application schema. The before-and-after catalogue comparison never sees it. The checker cannot establish ownership or tenant isolation for that relation.

**Fix.** Inventory relations across non-system schemas using schema-qualified identities. Explicitly define supported relation types and reject unsupported application schemas or unaccounted relations. Verify actual row-security catalogue flags.

### 39. [check] The checker and startup enforce different acceptance conditions

**`src/kazsocial/__init__.py:65–74` · K/gates.py:328–348 · T/support.py:69–98,171–194,210–233**

Startup runs the request-window validation. The external checker does not apply the same complete startup validation. The signature checker compares names and requiredness but omits parameter kinds and changed defaults. Its dependency check also does not enforce the documented exact network layer.

**Failure.** A developer receives a clean check for a module that subsequently prevents application startup, or accepts calls differently from the declared port. I reproduced acceptance of a network manifest at layer 7.

**Fix.** Share a single non-mutating readiness validator between startup and the external check. Compare callable signatures using actual supported call shapes and enforce the documented layer constraints.

### 40. [check] Ordinary module diagnostics still lack accurate Arabic remedies

**T/check.py:163,443,466–476 · T/profiles.py:389–404**

The diagnostic matching order allows generic rules to capture more specific errors. Known profile errors can still reach the Arabic fallback.

**Failure.** `place.network: no profile` produced the generic Arabic fallback. A wired method raising `NotWired` received an unrelated option-ID remedy. An Arabic-speaking developer following that remedy would change the wrong part of the module.

**Fix.** Emit structured diagnostic codes with explicit bilingual messages and remedies at the source. Test every emitted code, including malformed profiles and wired-method failures, independently of English substring matching.

---

**Review boundary.** The checker and runtime failures identified as reproduced above were exercised with in-memory fixtures or test doubles. The SQL concurrency and migration conclusions require execution against a disposable PostgreSQL instance with pgvector before they can be considered experimentally confirmed. No repository files were changed.