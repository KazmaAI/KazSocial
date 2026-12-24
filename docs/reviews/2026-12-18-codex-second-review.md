# 1. Verification of the 37 earlier findings

Reviewed commit `9e68262` against the original review and the settlement table in `docs/09-progress.md:245–289`.

**11 settled, 25 partly, 1 not settled.**

The repository was left unchanged. I ran read-only Python probes with bytecode generation disabled, including deliberately altered adapters and profiles held entirely in memory. I compared all 20 fenced blocks in the two guides and executed all nine runnable Python examples. I did not install packages, build wheels, start Docker, run migrations or contact live platforms. Database findings below are based on SQL inspection.

Paths use these abbreviations.

| Abbreviation | Repository path |
|---|---|
| EN | `docs/10-developer-guide.md` |
| AR | `docs/10-developer-guide.ar.md` |
| N | `templates/network/kazsocial_place_network/` |
| C | `templates/channel/kazsocial_desk_channel/` |
| GEN | `scripts/new_module.py` |
| K | `src/kazsocial/kernel/` |
| M | `src/kazsocial/modules/` |
| T | `src/kazsocial/testing/` |
| O | `src/kazsocial/options/` |
| P | `src/kazsocial/modules/profiles/services/profiles.py` |
| SQL7 | `src/kazsocial/modules/profiles/migrations/0007_add_module.sql` |
| SQL8 | `src/kazsocial/modules/profiles/migrations/0008_module_return.sql` |

| # | Verdict | Evidence |
|---|---|---|
| 1 | **partly** | `src/kazsocial/__init__.py:74–77` constructs adapters, and `M/runtime/services/host.py:24–63` implements intake. EN:866–913 still omits composition, dependencies and dispatch. The working test rebuilds the registry and constructs the services itself at `tests/test_step11_proof.py:211–244`. |
| 2 | **partly** | EN:626–633 and `N/adapters/network.py:87–93` have the correct types. `O/gates.py:350–359` falls through to verdict validation when `floors` returns verdicts. I reproduced a clean contract result with `floors` returning `FloorVerdict`. |
| 3 | **not settled** | EN:249–256 mentions an action map without naming or demonstrating `ACTION_METHODS`. `M/flows/services/loop.py:129–140,225–228,305–319` still supplies only the two shared action IDs. There is no working entry point for an arbitrary newly declared action. |
| 4 | **partly** | `M/governor/services/decide.py:105–122,236–271` checks missing and duplicate IDs. It accepts extra floors owned by any non-network module. `T/network.py:63–64` still rejects zero floors despite EN:630–631 expressly allowing them. |
| 5 | **settled** | `N/adapters/network.py:31–35` and `C/adapters/channel.py:30–32,94–96` perform no HTTP before raising. Both starter tests require an empty request history. The guide separately reintroduces unsafe advice, covered below. |
| 6 | **partly** | `N/checks.py:85–102` validates the permit and account. However, `N/checks.py:115` constructs a permit inside the shipped module. I confirmed that `K/gates.py:656–670` flags this example. `T/support.py:52–68` omits that gate and does not prove permit enforcement. |
| 7 | **settled** | `N/adapters/network.py:58–61` returns a denial for every declared floor, including well-formed proposals. |
| 8 | **partly** | `M/channels/adapters/store_postgres.py:81–172` now implements linking, expiry and attempts. `M/channels/services/desk.py:29,111–119` uses it. EN:838–839 still identifies the abstract port as the production store. Redemption is also non-atomic. |
| 9 | **partly** | `M/channels/services/desk.py:103–109,153–155,169–179` uses the connection adapter. The central `ChannelKind` and `CAPABILITIES` remain at `M/channels/ports.py:41–63,381–704`. A new channel cannot register its capabilities there through its package. |
| 10 | **partly** | EN:133–165 explains second-profile refusal, reset and addition. It still omits a usable call to `load_registered`, `apply_profile`, the tenant UUID, writer and `supplied` arguments required by P:110–133,606–630. |
| 11 | **partly** | `N/profiles/place.profile.toml:9–24` supplies both governor settings. I resolved its dependency closure. It excludes `flows`, `agent` and `channels`, and selects no model provider. The sample cannot independently run the advertised path. |
| 12 | **partly** | EN:362–382 and `M/channels/services/desk.py:79–96` agree on secret resolution. `M/security/adapters/vault.py:19–23`, `M/storage/adapters/tenant_routes.py:20–24` and `M/channels/adapters/store_postgres.py:53–62` remain unwired. Tenant routing is still missing from the guide and working composition. |
| 13 | **settled** | Both `http_call.py:43–44` guard their demonstration. Neither adapter imports and runs it during import. |
| 14 | **settled** | `O/gates.py:482–495` rejects `NotWired` from pure methods. I reproduced the rejection for `check`. |
| 15 | **partly** | `O/gates.py:416–422,461–512` now constructs wired adapters and recognizes method-specific options. EN:883–888 discusses freezing, not `Status.WIRED`. A wired adapter whose outward methods remain stubs still passes. |
| 16 | **settled** | The monitored-email use case works through P:363–380,643–662, SQL7:30–38 and `N/settings.py:29–36`. `tests/test_profiles.py:466–498` covers email validation. Arbitrary free-text settings remain unsupported. |
| 17 | **partly** | GEN:51–55 separates the defaults. EN:64–65 and AR:59–60 explicitly override the channel prefix with `river.`. I reproduced two `river.profile` declarations and overlapping prefixes using the documented arguments. |
| 18 | **settled** | `T/check.py:941–954,999–1005` retains all plugins for comparison. `T/network.py:136–145` compares private UUIDs against them. |
| 19 | **settled** | `T/deletion.py:156–168` generates fresh external IDs, control IDs and tombstone IDs. The original fixed-key collision is removed. |
| 20 | **partly** | `T/deletion.py:43–62,133–135` no longer requires `body`. `T/check.py:637–693` still fabricates arbitrary UUIDs, zeroes and text, and `T/deletion.py:91–99` assumes rows can be cloned. Legitimate constrained schemas still fail. |
| 21 | **partly** | `T/deletion.py:163–184` adds a control and checks restoration. Lines 169–172 permit an ineffective insert trigger when a later kind update clears the row. There is no person-deletion proof, independent kind-update proof or active-tombstone insert proof. |
| 22 | **partly** | `N/migrations/0001_notes.sql:48–69` blocks sequential text restoration for content tombstones. The clearing trigger at lines 31–38 still overlooks `subject`. Concurrent insertion also remains unprotected. |
| 23 | **partly** | `T/check.py:727–772` adds write probes, but misses changing an owned row into another tenant's row, does not exercise deletion, and treats unrelated insert errors as successful isolation. `K/sql.py:15–16` still misses quoted and schema-qualified tables. |
| 24 | **partly** | `T/check.py:957–968` installs the socket guard. `M/security/adapters/isolate.py:64–79` patches selected Python interfaces. This is incomplete isolation. SDK, permit and journal requirements remain largely untested. |
| 25 | **settled** | `T/check.py:488–520,845–877` generates a unique name, refuses an existing container and tracks whether this run created it. |
| 26 | **partly** | `M/runtime/services/host.py:81–116` now maps interactions, resolves people, advances cursors and invokes flows. EN:394–400 still lacks that walkthrough. The implementation drops thread identity and can permanently lose flow execution after an intake failure. |
| 27 | **partly** | `M/flows/services/dispatch.py:29–34,45–58` distinguishes person and conversation roles. Host discards `conversation_external_id`, the conversation store methods remain stubs, and the shared window checks are never invoked by the send path. |
| 28 | **settled** | EN:318–321,569–571 permits continuing uncertainty. `M/effects/ports.py:96–112` provides the conversion, and `M/runtime/services/host.py:65–73` invokes it through the effect service. |
| 29 | **partly** | `N/kinds.py:31–39` now declares reply public. `N/adapters/network.py:48–55` still advertises private messages and deletion without corresponding action declarations or bindings. |
| 30 | **settled** | `T/check.py:403–414` classifies dual-port implementations as channels. `T/channel.py:43–68` rejects the network port and the three prohibited registries. |
| 31 | **partly** | `T/support.py:141–161,176–201` adds dependency, fingerprint, anchor and async checks. I reproduced acceptance of a layer-7 channel and a required `acknowledge` argument. Missing record annotations and nonexistent tables remain silent at `K/gates.py:599–606`. |
| 32 | **partly** | P:415–423 rejects an empty profile. `T/profiles.py:57–59,126–168,373–374` still accepts no profile, missing versions, floor and table options, and profiles omitting all actions. I reproduced an accepted missing version subsequently refused by `application_sql`. |
| 33 | **partly** | GEN:58–89,124–160 rejects the originally listed invalid names and quotes and excludes common caches. Its substitutions still alter accepted Arabic titles. I reproduced `نهر PlacePlus` becoming `نهر RiverPlus`. |
| 34 | **settled** | `C/adapters/channel.py:34` matches the optional argument. `C/simulator.py:28–45` issues fresh codes and consumes them. The checker still misses the signature regression, covered by finding 31. |
| 35 | **partly** | EN:110–184 adds prerequisites, migration naming and wheel commands. It mixes repository-root and package-directory commands, omits working channel commands and does not demonstrate a clean environment. `tests/test_module_template.py:183–192` explicitly injects the source checkout into the wheel test. |
| 36 | **partly** | EN:41–42,537–560,873–877 clarifies held options, consent, tombstone columns and import scanning. EN:385–391 and AR:357–361 still incorrectly prescribe `NotWired` for a missing network header and absent handshake. |
| 37 | **partly** | The five original translation discrepancies are corrected. All 20 fenced blocks match exactly. The Arabic diagnostic fallback remains at `T/check.py:382–392`. I reproduced it for an empty profile, mismatched floors and overlapping prefixes. |

# 2. New findings, ordered by severity

The following findings concern additional failure scenarios exposed by the current implementation, including regressions and incomplete safeguards in the settlement work.

## Critical

### 1. [runtime] A draft-only or private flow can publish a public reply

**`M/flows/services/loop.py:83–98,119–140`**  
**`M/flows/ports.py:83–107`**

`match` checks only trigger, network and interaction kind. It ignores workspace, person, circuit, group, subject, language and active hours. `run` selects the first match and hardcodes `flows.answer` and `conversations.reply`, regardless of the configured action or incoming visibility.

**Failure.** I supplied a private interaction to an Arabic-only `flows.draft` flow scoped to another workspace. The in-memory execution reached `_send` with `flows.answer` and `conversations.reply`. With a permissive governor and working adapter, private material can become a public reply.

**Fix.** Evaluate every configured condition before drafting. Dispatch the selected flow action explicitly. Reject unsupported actions and prohibit public replies to private interactions independently of the adapter.

### 2. [runtime] Approval of one draft authorizes a different draft

**`M/governor/services/decide.py:723–738`**  
**`M/flows/services/loop.py:153–160,240–246`**  
**`M/governor/migrations/0004_approval_tally.sql:32–49,369–384`**

The governor searches by interaction ID alone. The SQL checks whether the approved request's own draft is still live. Neither compares it with the actual draft and version about to be sent.

**Failure.** A reviewer approves draft A. Before execution, another caller supplies draft B for the same interaction through `reply_now`. A remains unchanged, so its approval can authorize B's text. The later answer-slot conflict occurs after delivery.

**Fix.** Bind decisions and permits to the exact account, action, interaction, draft ID, version and content digest. Verify and claim that same approval atomically before sending.

### 3. [runtime] Concurrent deliveries can send twice

**`M/effects/adapters/journal_sql.py:42–63`**  
**`M/effects/services/service.py:110–121`**  
**`M/flows/services/loop.py:260–287,355–358`**

Journal insertion uses `ON CONFLICT DO NOTHING`, then returns the existing record. Every caller receiving `PENDING` executes the action. The flow claims its unique answer slot after the external call.

**Failure.** Two workers start the same reply before either finishes. Both observe the pending journal entry and both send. I reproduced two action executions using the same pending record. A second failure occurs when a different draft version generates a different idempotency key for an already answered interaction.

**Fix.** Atomically claim the answer slot and exclusive journal execution before external work. Only the claimant may send. A stale in-flight record requires reconciliation before another attempt.

### 4. [runtime] Disabled or removed platforms remain operational

**`M/runtime/services/host.py:34–63`**  
**`M/channels/services/desk.py:37–74,103–109`**  
**`M/governor/services/decide.py:319–352`**  
**`SQL7:90–109`**

Intake checks neither tenant module activation nor account status. The desk checks neither connection activation nor the channel's tenant option. The governor checks only the network option, ignoring the owning module and individual action option.

**Failure.** Remove a staff channel while retaining its connection. The desk can still verify webhooks, redeem codes, decide cards and send new cards. Remove a network and its host can still poll, store inbound data and invoke drafting. Disable an individual reply option while leaving the network enabled and the governor still passes its feature check.

The existing proof actually creates disabled connections at `tests/test_step11_proof.py:477–487` and uses them successfully.

**Fix.** Resolve the tenant's effective module and option state at every runtime entry point. Check account and connection status, then recheck the specific outward capability immediately before execution. Preserve separate deletion and retention duties following removal.

### 5. [runtime] A malformed floor verdict can grant permission

**`M/governor/services/decide.py:105–122,245–270`**  
**`M/conversations/ports.py:457–463`**  
**`O/gates.py:247–267`**

The governor uses truthiness for `allowed`. Dataclass annotations do not enforce Boolean values.

**Failure.** I returned `FloorVerdict("place.floor.one_rule", "false")`. The Python contract reported no problem and the governor returned `None` from its floor step, allowing processing to continue.

**Fix.** Require `FloorVerdict` instances and an actual Boolean for every verdict. Only `allowed is True` permits progress. Put shape validation inside the fail-closed exception boundary and share it with the checker.

### 6. [runtime] Intake erases opt-outs and privacy restrictions

**`M/runtime/services/host.py:87–93`**  
**`M/conversations/ports.py:216–222`**  
**`M/conversations/adapters/store_sql.py:196–222`**  
**`M/conversations/services/private.py:75–83`**

Host constructs a fresh `NetworkPerson` with empty tags and `restricted=False`. The upsert replaces the stored tags and restriction flag with those defaults.

**Failure.** A person opts out, which adds `never_reply`. Their next incoming interaction removes that tag. It also clears an existing restriction and any organisation-assigned groups used by circuits. Even a duplicate event reaches this upsert before interaction deduplication.

**Fix.** Separate network-observed identity updates from organisation-managed state. Intake must never overwrite restrictions, opt-outs or assigned tags. Check these rights before subsequent processing.

### 7. [runtime] Approval-card sends bypass the effect journal and stop switch

**`M/channels/services/desk.py:52–74`**  
**`M/effects/permit.py:1–5`**  
**`EN:858–862`, `AR:804–807`**

The desk directly awaits `send_card`. It has no effect-service dependency. The framework explicitly requires the stop switch even for actions exempt from permits.

**Failure.** The chat provider accepts a card, but the connection times out before `_note`. There is no journal outcome or durable idempotency claim. Another attempt can send a second card. A tenant-wide stop switch is never consulted on this path.

**Fix.** Journal each card delivery under a stable request-and-link key. Check the applicable stop switch, persist uncertainty and reconcile before retrying.

### 8. [runtime] One-time linking is vulnerable to concurrent redemption

**`M/channels/adapters/store_postgres.py:119–160`**  
**`M/channels/services/desk.py:111–119`**

Redemption selects outstanding hashes without locking them. Its subsequent update identifies the row by ID alone. It does not require that the code remain unspent, unrevoked and unexpired.

**Failure.** Two concurrent redemptions read the same outstanding code. Both can update the link successfully. The second can replace the external identity established by the first. The separate direct-chat update can also leave the identity and destination inconsistent.

**Fix.** Consume the code with one conditional database operation or a locked transaction, checking all validity conditions at consumption. Store the verified sender and actual direct-chat ID in that transaction.

## High

### 9. [runtime] Account-specific approval policies can be applied to another account

**`M/governor/services/decide.py:541–559`**  
**`M/governor/migrations/0001_governor.sql:4–24`**  
**`M/flows/services/loop.py:235–246`**

The request opener selects the highest-priority active policy by action alone. It ignores workspace, account and the flow's `approval_policy_id`.

**Failure.** Account A requires two reviewers. Account B has a higher-priority policy requiring one. A reply on A can receive B's one-reviewer policy.

**Fix.** Resolve the policy against the account, workspace and explicit flow policy. Define precedence for applicable global and specific policies. Reject conflicting or unavailable required policies.

### 10. [runtime] The approval desk can disclose drafts to unrelated staff

**`M/channels/services/desk.py:59–74,160–167`**  
**`M/governor/migrations/0001_governor.sql:252–282`**

Card recipients are all active linked members with a direct chat on the connection. The desk does not establish that they may review that request. The database checks approval authority when deciding, after the text has been sent.

**Failure.** A linked support employee receives a confidential draft for an account they cannot approve. The employee's eventual rejection by the approval guard cannot undo disclosure.

**Fix.** Resolve eligible recipients before sending, using active membership, applicable roles, workspace, account and delegation scope. Keep the decision-time authorization check as well.

### 11. [runtime] A webhook can decide a card issued through a different link

**`M/channels/services/desk.py:121–156`**  
**`M/channels/migrations/0001_channels.sql:269–303`**

The desk verifies that the sender's member ID equals the card's member ID. It never compares the sender's link with the card's `link_id`. It then overwrites the card's channel with the current adapter.

**Failure.** A member linked through two connections submits a card reference through the other connection. The original link is still valid, so the SQL guard can accept the decision and record the wrong channel.

**Fix.** Bind the callback to the original link, connection, card, request and version. Require an exact match and preserve the channel recorded when the card was issued.

### 12. [runtime] Approval completion records refused and unknown sends as done

**`M/flows/services/loop.py:316–323`**  
**`M/flows/adapters/flow_sql.py:147–155`**

`_publish_approved` unconditionally finishes the waiting run and marks the approval executed after `_deliver`, regardless of outcome.

**Failure.** I returned `Outcome.REFUSED` from delivery. Both `finish_waiting` and `mark_sent` were invoked. An unknown outcome follows the same path, producing a completed run for a send whose result is unresolved.

**Fix.** Persist the actual outcome. Keep unknown sends in an explicit reconciliation state, release safely refused answer slots when appropriate and mark an approval sent only when execution is established.

### 13. [runtime] Approval does not automatically resume the flow

**`M/channels/services/desk.py:153–158`**  
**`M/flows/services/loop.py:292–323`**  
**`tests/test_step11_proof.py:349–358`**

A button press updates the database. No production caller invokes `_publish_approved`. The proof explicitly calls this private method after the simulated approval.

**Failure.** An organisation enables required approval. Staff approve a card successfully, but the waiting reply remains unsent indefinitely.

**Fix.** Add a durable approval-completion event or job that resumes the exact waiting run. Handle rejection, expiry, supersession and duplicate completion events through the same lifecycle.

### 14. [runtime] Private-message addressing and eligibility can diverge

**`M/flows/services/loop.py:207–243`**  
**`M/flows/services/dispatch.py:29–34,45–58`**  
**`M/runtime/services/host.py:94–100`**  
**`M/conversations/adapters/postgres.py:123–127`**

`send_private` discards its account argument and accepts a caller-supplied person without checking that the person authored the interaction. The `person` role uses that person's external ID. The `conversation` role requires a thread that Host never persists.

**Failure.** A draft answering person A can be submitted with person B as the recipient. Alternatively, a correctly configured thread-based adapter cannot send because `conversation_id` is absent. Shared opt-out, reply-window and approved-template checks are still missing.

**Fix.** Resolve and persist account-bound threads during intake. Require agreement between draft, interaction, account, person and thread. Execute the shared private-message rules before issuing the permit.

### 15. [runtime] A committed cursor can permanently skip unfinished work

**`M/runtime/services/host.py:101–116`**  
**`M/conversations/adapters/store_sql.py:402–432`**

All interactions and the new cursor commit before any flow runs. A replay generates new interaction IDs, and duplicate inserts are ignored.

**Failure.** A poll returns ten messages. The model fails on the first. The cursor has already advanced past all ten. Replaying the batch does not recover the remaining nine because their newly generated IDs were never inserted.

**Fix.** Persist durable flow work together with each newly inserted interaction and cursor. Return the actual inserted identities. Process pending work independently with idempotent claims.

### 16. [runtime] Temporary private content is never reliably cleared

**`M/runtime/services/host.py:93–100`**  
**`M/conversations/adapters/postgres.py:183–187`**  
**`M/conversations/services/private.py:86–94`**  
**`M/conversations/migrations/0001_conversations.sql:548–578`**

Host assigns a fixed one-day expiry. Both cleanup entry points and the release method remain unwired. The database guard checks writes and updates, which do not occur automatically at expiry.

**Failure.** A private interaction stored without consent remains readable after its expiry if nobody updates the row. An organisation configured for immediate removal can instead encounter failed intake because Host always requests one day.

**Fix.** Calculate retention from the effective policy, enforce expiry on reads, wire scheduled cleanup and release text after handling or refusal.

### 17. [runtime] Reconciliation can overwrite the wrong effect

**`M/runtime/services/host.py:65–73`**  
**`M/effects/services/service.py:128–134`**  
**`M/effects/adapters/journal_sql.py:115–135`**

The caller independently supplies network, account and effect ID. Host does not verify the journal target or returned `EffectResult.effect_id`. The SQL update has no `status = 'unknown'` condition.

**Failure.** A result from account B is recorded against account A's effect. A late reconciliation can also overwrite a previously completed effect. The publication and flow records remain inconsistent.

**Fix.** Load the effect first, derive its account and network from stored data, require matching identities and conditionally transition only unresolved effects. Update associated publication and run state consistently.

### 18. [runtime] Configuration failures become unknown external outcomes

**`M/flows/services/loop.py:363–389`**  
**`M/effects/services/service.py:113–121`**  
**`M/runtime/services/registry.py:55–63`**

Adapter lookup and binding validation happen after creation of a pending publication, inside a blanket exception handler that converts every failure into `UNKNOWN`.

**Failure.** I exercised the untouched network starter through `_deliver`. Its missing action binding produced an unknown effect and a pending publication, with no platform call and no publication-state update.

**Fix.** Validate the adapter, capability, binding and arguments before beginning delivery. Distinguish proven pre-send refusal from genuinely uncertain transport failure.

### 19. [profiles] A different module's profile can bypass required inputs

**`P:696–743,803–856`**

`_own_profile` accepts any registered `profile_id`. `_addition_shape` copies that profile's modules and inputs, then appends the requested module. It also ignores the profile's inheritance chain.

**Failure.** I added `place.network` using `desk.profile` and an explicit `place.network` option. The service produced addition SQL without the required monitored email. I also reproduced a child profile whose inherited email input was enforced by `apply_profile` and omitted by `add_module`.

**Fix.** Validate profile ownership, resolve inheritance through the same implementation as profile application and preserve mandatory inputs independently of caller-selected options.

### 20. [profiles] SQL trusts the caller to describe the module being added or removed

**`SQL8:83–109,124–136,215–246,276–295`**

The installed-module comparison establishes the installed inventory. It does not establish that `p_modules` contains the requested module and its dependencies, that the options belong to it, or that `p_inputs` contains its actual requirements. Removal trusts its supplied option list.

**Failure.** A faulty database caller can add a network with missing dependencies and an empty required-input list. Removal can leave its network option enabled or disable another module's options.

**Fix.** Install authoritative module-to-option, dependency, network and required-input metadata. Derive or strictly verify the requested changes against those records inside the database transaction.

### 21. [profiles] An explicit off choice made during removal can be undone

**`P:948–961,964–982`**  
**`SQL8:25–43,52–61,215–225`**

The normal option-choice writer updates only `enabled`. When an option already carries `off_cause='removal'`, explicitly setting it to false leaves that cause unchanged. The module-choice writer similarly preserves `kept_floors` when explicitly switching an already removed module off.

**Failure.** Remove a network, explicitly disable publishing while it is absent, then add the network again. Publishing is restored because the later organisation choice was never recorded.

**Fix.** Have deliberate choice operations explicitly record their origin and clear restoration metadata. Represent retained floor obligations separately from the reason a module is disabled.

### 22. [profiles] Restoration violates the advertised idempotence and misreports effective options

**`SQL8:155–181,221–239`**  
**`P:813–858`**  
**`tests/test_schema_postgres.py:4802–4868`**

The first restoration ignores organisation-disabled options listed in the profile. An identical second call sees `restoring=false` and refuses those same disabled options. Python returns its proposed option set without receiving the actual database outcome.

**Failure.** Disable `bluesky.reply`, remove Bluesky and restore it. The first call preserves the disabled reply. The second identical call raises. The first returned `Resolved` can nevertheless advertise reply as enabled.

**Fix.** Calculate the effective delta per option using persisted choice origins. Return the resulting database state. Test repeated restoration with organisation-disabled options.

### 23. [profiles] Concurrent lifecycle operations can leave invalid dependencies

**`SQL8:155–188,215–239,270–295`**  
**`M/profiles/migrations/0004_rule_install.sql:211–234`**

The addition and removal functions check current state without serializing changes for the organisation. The module trigger checks disabling dependencies but immediately permits module insertion.

**Failure.** One transaction adds module A requiring B while another removes B. Each can observe a state where its own operation is permitted. The final organisation can have A enabled with B disabled.

**Fix.** Serialize profile application, addition, removal and deliberate choices using a shared tenant-level transaction lock. Verify dependency closure again under that lock.

### 24. [profiles] An upgrade loses the origin of previously removed options

**`SQL7:309–316`**  
**`SQL8:8–21`**

Migration 0007 turns enabled options off during removal without recording their origin. Migration 0008 classifies every previously disabled option as `organisation`, including options disabled by the preceding implementation.

**Failure.** An organisation removes a network while running the 0007 schema, then upgrades to 0008. Re-adding the network restores the module but leaves previously enabled options disabled.

**Fix.** Provide an explicit upgrade reconciliation for removed modules. Where historical intent is unknowable, preserve the safe off state and surface the unresolved options for deliberate restoration. Test upgrading populated databases.

### 25. [check] A module can pass without a usable runtime binding

**`T/network.py:43–70`**  
**`M/runtime/services/registry.py:76–99,126–141`**

The checker never builds the runtime registry or validates `ACTION_METHODS`. Runtime indexes adapters by option ID and method maps by network ID, without proving that these IDs correspond.

**Failure.** I reproduced two clean Python contract results. One module declared a malformed action role that subsequently caused `build_registry` to raise. Another declared `place.service` as its network while keeping the adapter option `place.network`. Its profile also passed, but runtime lookup failed.

**Fix.** Build the actual registry during checking. Require a unique reachable adapter for each network and channel. Validate mapped action IDs, method existence, role-compatible signatures, duplicate bindings and network identity.

### 26. [check] Wired methods and webhook verification can be nonfunctional

**`O/gates.py:322–342,447–512`**  
**`T/channel.py:71–149`**

A wired method can raise `NotWired` without a reported problem. Ordinary exceptions from wired outward methods can also be ignored. Webhook verification exercises only an empty request. Simulator discovery succeeds with no simulator.

**Failure.** I reproduced clean checks for a network class marked `WIRED` whose outward methods remained stubs, a verifier that accepted every nonempty body, and a staff module with its simulator removed.

**Fix.** Require positive and negative behavioural fixtures for each wired capability. Exercise valid requests, missing signatures, incorrect signatures, replay and malformed payloads. Require the documented simulator or an equivalent declared test fixture.

### 27. [check] The database proof can certify an unrelated or incomplete deletion

**`T/check.py:696–707,816–841,916–930`**  
**`T/deletion.py:43–62,113–123,152–184`**

One account belonging to the first selected module is reused for every network. Only one text column per table is examined. An arbitrary write-back error generally counts as protection.

**Failure.** A network-specific trigger correctly filters its own accounts and fails when checked second against another network's account. Conversely, a table with `body` and `original_text` passes when only `body` is cleared. A constraint rejecting the particular string `back` can masquerade as tombstone enforcement.

**Fix.** Use a separate account per network and explicit fixtures describing protected content columns. Test each obligation independently, including a successful baseline write using the same values before deletion.

### 28. [starter] The deletion trigger can erase unrelated content and permit concurrent resurrection

**`N/migrations/0001_notes.sql:31–38,53–60`**

The clearing trigger ignores the subject. The insertion guard checks for a visible tombstone without synchronization with concurrent deletion.

**Failure.** A person and a post share external ID `42`. A person tombstone erases the unrelated post's note. Separately, concurrent content insertion and tombstone creation can each miss the other transaction's uncommitted row, leaving retained text after both commit.

**Fix.** Scope deletion to the correct subject and ownership. Serialize content writes and tombstone application on the same tenant, account, subject and external-object identity.

## Significant

### 29. [profiles] Profile `options_off` choices disappear during addition

**`P:738–743,875–879`**  
**`SQL8:160–171,226–246`**

Addition passes the off list to SQL, which uses it only for conflict detection. It inserts no disabled option rows.

**Failure.** A module profile explicitly disables an optional capability. Adding it to a running organisation creates no record of that choice. A later addition can enable it because the database has no organisation-off row.

**Fix.** Define the intended treatment of module-profile defaults. Persist explicit off choices for previously absent options and preserve their origin consistently across application and addition.

### 30. [profiles] Setting validation differs between Python and SQL

**`P:363–380,1100–1117`**  
**`SQL7:25–68`**  
**`M/governor/settings.py:24–39`**

Python validates token choices. Installed bounds contain no choice lists. SQL accepts any token fitting the general pattern. It also skips integer type checking when both numeric bounds are absent.

**Failure.** A database caller supplies `governor.public_approval = "sometimes"`. SQL accepts the token. The governor subsequently refuses public actions because the setting is unknown. An unbounded integer setting can similarly receive a nonnumeric value.

**Fix.** Include complete setting definitions in installed rule metadata and its digest. Enforce choices and declared types independently of numeric bounds.

### 31. [profiles] Unrelated governor settings can prevent adding an independent module

**`P:836–846,472–479`**

Every addition imports the organisation's existing governor settings into its validation profile. The validator then demands that the addition itself include the governor.

**Failure.** I reproduced adding `i18n` to an organisation that already had `governor.circuit.default`. The service refused because the addition did not require `governor`, even though the operation had no network or governor setting of its own.

**Fix.** Consult stored governor values only when evaluating a network addition. Validate existing settings against the organisation's existing modules and proposed settings against the appropriate combined state.

### 32. [runtime] Inbound network identity and interaction kinds are not validated

**`M/runtime/services/host.py:84–100`**  
**`M/conversations/adapters/store_sql.py:404–416`**

Host checks the external account ID, ignores `ReceivedInteraction.network` and writes the account's network instead. It accepts an arbitrary interaction kind without registry validation.

**Failure.** I submitted an interaction reporting `other.network` and `unregistered.kind`. Host stored it under `place.network` and handed it to the flow service. A generic interaction flow can therefore process incorrectly routed data.

**Fix.** Validate network identity, registered interaction ownership, visibility and account identity before any person or interaction write. Reject inconsistent batches explicitly.

### 33. [runtime] Deleted people can regain stored handle history

**`M/conversations/adapters/store_sql.py:196–222`**  
**`M/conversations/migrations/0001_conversations.sql:886–899,919–953`**

The database clears handles for a deleted person and suppresses the name on subsequent person upserts. The Python upsert separately inserts the original incoming handle into `conv_handles`.

**Failure.** A platform redelivers an old event for a person with an active tombstone. The main person row remains blank, but the previously deleted handle is recorded again in history.

**Fix.** Enforce the person tombstone on handle insertion and derive history from the permitted stored identity. Refuse identity-history writes while deletion applies.

### 34. [runtime] The desk silently omits recipients and permanently exhausts linking attempts

**`M/channels/services/desk.py:46–50,111–119,160–167`**  
**`M/channels/adapters/store_postgres.py:162–170,191–208`**  
**`M/channels/migrations/0003_link_attempts.sql:5–14`**

The desk reads one page of 200 links, filters by connection afterward and ignores the continuation cursor. Every non-button text counts as a linking attempt. The counter has no expiry or reset.

**Failure.** Historical or other-connection links fill the first page, leaving current reviewers without cards. A member sending five ordinary text messages can permanently lose the ability to link a new code.

**Fix.** Filter eligible links in the database and follow every page. Recognize explicit linking requests, implement a bounded attempt window and clear appropriate counters after successful verification.

### 35. [runtime] Approval cards omit the documented channel fallback and Arabic path

**`M/channels/services/desk.py:64–73`**  
**`M/channels/ports.py:183–200,256–268,381–384`**

The desk hardcodes English labels, supplies no fallback commands and does not consult channel capabilities or connection locale.

**Failure.** An Arabic organisation receives English approvals. A channel without interactive buttons receives a card it cannot use, despite the port explicitly providing a text fallback.

**Fix.** Obtain capabilities from the installed channel, localize the card using the connection or member locale and implement equivalent authenticated text decisions where buttons are unavailable.

### 36. [guide] Both guides instruct developers to violate the checker

**`EN:328–333,385–392,841–854`**  
**`AR:302–306,357–361,790–802`**  
**`O/gates.py:345–374,491–512`**

The guides allow a stub `send_card` to call HTTP and then raise `NotWired`. They also prescribe `NotWired` for unproved webhook verification and an unsupported challenge. The checker rejects those behaviours.

**Failure.** A developer follows the staff-channel instructions literally. The resulting implementation sends before raising, fails the check and risks performing an outward action during a stub invocation.

**Fix.** Remove the HTTP-before-`NotWired` exception. Document the complete pure-method matrix, including `False`, `None` and `()` responses, separately from unwired outward calls.

### 37. [guide] The template walkthrough describes files and features that are absent

**`EN:64–73,236–240,394–400`**  
**`AR:58–66,215–218,363–367`**  
**`N/settings.py:24–36`**  
**`M/runtime/services/host.py:75–79`**

The guides override the safe channel prefix, describe a `place.reply.max_chars` setting of 500 that the starter does not declare, and present stream intake without explaining that the runtime always raises `NotWired` for it.

**Failure.** A developer creates the documented pair and encounters registry collisions. Another builds a stream-only network that passes the intake declaration check but cannot receive anything from the runtime.

**Fix.** Generate and test both documented commands together. Replace the nonexistent setting example with the actual starter declaration. Publish a precise support matrix for polling, webhook and stream intake.

### 38. [guide] The working transition from starter to installed module remains undocumented

**`EN:230–256,326–333,866–913`**  
**`AR:209–232,300–306,811–853`**  
**`M/runtime/services/registry.py:25–32,126–141`**  
**`O/gates.py:416–422`**

Neither guide explains method-level `Status.WIRED`, `ACTION_METHODS`, the five argument roles, shared versus platform action IDs, registry construction, runtime injection or how to invoke a working path.

**Failure.** A developer implements `reply`, changes its option status and passes the checker. The framework still cannot dispatch the reply because the package contains no runtime binding or the binding uses the wrong action ID.

**Fix.** Add one executable walkthrough per starter that wires a single capability, installs the package, applies or adds it to an organisation, constructs the runtime and executes a simulator-backed action. Use those exact walkthroughs as acceptance tests in both languages.

### 39. [check] Frozen external contracts depend on the repository checkout

**`T/support.py:185–188`**  
**`K/gates.py:635–650`**  
**`pyproject.toml:23–24`**

The checker obtains valid decisions from `docs/04-decisions.md` relative to its installed Python file. The KazSocial wheel packages `src/kazsocial`, excluding that repository-level document.

**Failure.** An external module with a valid frozen fingerprint and decided number passes against an editable checkout. In a clean wheel installation, the checker reads an empty decision list and refuses the same contract.

**Fix.** Package the authoritative decision metadata as a versioned resource. Define how an independently maintained module can record a contract decision without editing KazSocial's repository.

### 40. [check] The checker can report success for an unseen table

**`K/sql.py:15–16,30–39`**  
**`T/check.py:710–713,916–938`**  
**`T/deletion.py:54–62`**

Both the row-security probe and deletion proof derive their table inventory from the same restrictive regular expression.

**Failure.** I confirmed that `CREATE TABLE public.place_more (...)` and a quoted table declaration both produce an empty parsed inventory. An additional unprotected table created this way can escape both checks, while the ordinary starter table passes.

**Fix.** Compare the database catalogue before and after each module's migrations. Run tenant, ownership, policy and deletion checks against the actual created relations. Refuse unsupported or unaccounted-for relations explicitly.