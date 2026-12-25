# Moderation core (branch moderation-core)

Built 25 December 2026. No test was run (the owner forbids it on this PC):
only compile, import, `--collect-only` (61 tests in
`tests/test_moderation_core.py`) and the two generators.

## What was built

- `adapters/pii.py` `PatternPiiDetector`, `adapters/injection.py`
  `HeuristicInjectionDetector`: standard library only, on folded text with each
  place kept (`adapters/_shadow.py`), bounded patterns.
- `adapters/classifiers.py` `ModelClassifier`: the tenant's model
  (`ModelRole.MODERATION`), text inside the data fence, JSON answer "yes"/"no"
  per check. Anything else gives no result: "cannot tell".
- `adapters/store.py`: every method. A verdict keeps check, place and score,
  never the text.
- Services: `policies` (`policy_for`, `save_policy`, `decide`), `outgoing`
  (all three), `incoming` (`triage`, `escalation_triggers`), `blocklists`
  (`save_list`, `add`, `remove`, `match`).
- A floor about words: `FloorVerdict.check`. `Governor(words=...)` judges the
  draft version's text for floors that name a check; the composition passes
  `ModelClassifier`. WhatsApp's five floors name one each.
- Four new checks: `general_assistant`, `sensitive_id_request`,
  `health_information`, `third_party_conversation`; `impersonation` is reused.

## Contract changes

No module's contract is frozen, so these were made, each with a default that
changes nothing for present code: `FloorVerdict.check`,
`ModerationInput.subject_ref` (the draft a verdict is kept with), the four
`Check` values, `clear_checks`. `kernel.text.fold` now folds Arabic-Indic and
extended Arabic-Indic digits to 0-9, as its docstring and `i18n/numerals.py`
already said it did.

## What holds

- A check with no result holds for a person; it never passes.
- A floor's words are judged again at every decision. The handoff (recheck and
  the final gate) asks no model: it takes the answer the decision was given for
  those very words, held in memory.
- A floor clears only when the draft's words are known: no version extras, or a
  template whose recorded wording is the text.
- Incoming always checks crisis, self-harm, threat, legal threat, child safety
  (escalate) and injection (approval). With no model every message escalates.

## Choices

- A model's "yes" leaves the floor with a person; it does not refuse the send.
- The model is told to answer "yes" when unsure.
- Phrases and hashtags lists are refused: the table holds words, users and
  domains. A phrase works as a words entry.
- An entry with `expires_at` is refused: the table has no column for it.
- A policy's `languages` do not narrow it. No policy set: only blocklists (and
  for incoming, the built-in checks) apply.
- Personal data and links are answered by their own detector, not the model.

## Step 7, events, rights and triage (second task)

Only compile, import, `--collect-only` (26 tests in
`tests/test_moderation_flow.py`) and the two generators. No test was run.

- Governor step 7: with `publish=` and a before-publish policy or a blocklist,
  `check_before_publish` judges the draft's words. ALLOW and FLAG pass, BLOCK
  and IGNORE refuse, anything else asks a person. Words that are not known ask.
  Without `publish=`, a policy now asks a person (it used to refuse for ever).
  An ASK ends nothing: the later checks run and a person's vote satisfies it.
- No model call in a transaction: the only caller of the governor's checks is
  `flows/services/loop.py` (`decide` in `_execute_route`, `recheck` inside the
  effect's action, `check_feature`, `_still_asking` from the final gate). The
  last three ask no model. `EffectService.perform` refuses an open transaction,
  and the governor asks no model while `database.in_transaction()`.
- Fixed from the first task: the final gate refused a send whose floor the
  model had cleared, because it asked the network again and wanted a person.
- Floors of Messenger and Instagram: only `disclosure` is about words; it names
  the new check `automation_undisclosed`. No existing check fitted. A person is
  still asked today, since other floors there name none.
- `moderation.flagged`: the store writes it with the verdict, in the same
  transaction, for every kept verdict but ALLOW. No text in it.
- Saving policies and lists requires `moderation.manage`.
- Incoming: `FlowService(triage=)`, a new optional argument, triages in `run`
  before any flow. The governor reads the kept verdict: ESCALATE and
  REQUIRE_APPROVAL ask a person, BLOCK and IGNORE refuse. A triage that raises
  keeps the work for later.
- Outgoing, a BLOCK is no longer lost to an ESCALATE.

## Needed from composition.py (not changed here)

Imports: `PatternPiiDetector`, `UrlhausLinks`, `HeuristicInjectionDetector`,
`HeuristicBotDetector` from `moderation.adapters`; `DraftModeration`,
`TriageService`, `ModerationPolicyService` from `moderation.services`. Then:

    model = ModelClassifier({"models": needs.models})
    rules = ModerationPolicyService(moderation)
    publish = DraftModeration((model,), PatternPiiDetector(config),
                              UrlhausLinks(config), moderation, rules)
    triage = TriageService((model,), (HeuristicInjectionDetector(config),),
                           HeuristicBotDetector(config), moderation, rules)
    Governor(..., words=model, publish=publish)
    FlowService(..., modules=needs.modules, triage=triage)

Give both or neither: triage without `publish=` flags and holds nothing.

## Still open

- Run the tests in January.
- Until composition gives `publish=` and `triage=`, step 7 only asks a person
  and nothing is triaged.
- Once `triage=` is given, a moderation model that does not answer makes every
  reply wait for a person. Tests with a fake model will need it to answer.
- Once given, `tests/test_could_not_tell.py` meets new reads (`results`,
  `blocklists`, the policy and blocklist reads of the outgoing checks); each
  needs its line.
- The circuit step still refuses any words or user blocklist hit, whatever
  the list's action says.
- A send recovered from an approval claimed by another process has no kept
  answers: a model rule then asks, and only a person's vote lets it go.
- `policies.override` (no audit port), `triage_account`,
  `blocklists.import_file`, the link checkers, vendor classifiers and bot
  scoring stay stubs. All three link checkers are outside vendors whose terms
  are not read; a link rule therefore holds any draft with a link.
- The pattern detector finds no names or postal addresses.
- The floors judge the reply's words alone, without the conversation:
  `no_forward_chat` and `no_general_assistant` are the weakest.
- The composition's model is the drafting one; if it does not route by role,
  the moderation call fails and a person decides.

## Setting the rules (brief rules-core)

Built, not run (no tests on this PC):

- Circuits, on `Governor`: `circuits`, `preview_circuit`, `save_circuit`, `set_circuit_mode`.
  They check `settings.view` or `settings.manage`. An `open` circuit is refused where the
  default circuit is `allowlist` or `closed`. Each save writes its audit line.
- Flows: `flows`, `get`, `create`, `update`, `pause`, `resume`, `archive`, `try_message`,
  with `behaviour.view` or `behaviour.manage`. "Publish" is `resume` of a paused flow.
  `try_message` stores nothing and does not ask the governor.
- Approval policies: list, save, switch off, simulate, three templates. One row is one
  action, one account or all, one role at most. What the table cannot hold is refused.
  A change closes the requests still pending under the policy.
- Timing: quiet hours, blackout periods, posting caps (now counted from allowed
  decisions; past a cap is a hold), next allowed time.
- Engagement: bots, verified, followers, replies per person a day, read in the circuit
  step. The never-reply list is a users blocklist that ignores or blocks.
- Escalation: raise, acknowledge, resolve, list. An unfinished one makes its
  conversation wait for a person. Crisis: declare, stand down, current.
- A blocklist at the circuit step now follows the list's action.

Still open:

- `composition.py` builds none of the services that write rules (telegram-desk). Each
  takes the stores `build_runtime` already has, plus `PostgresApprovalStore`.
- Nothing sends staff a notice from `governor.crisis_changed` or
  `governor.escalation_raised`.
- Two sends decided at the same moment can both pass a cap; the check at the hand-off
  then holds both.
- Circuits have no organisation or workspace row: the organisation's default is the
  setting `governor.circuit.default`.
- Not saved because nothing reads them: languages, account age, replies to replies,
  approval chains, several roles, risk, automatic-approval rules.
- Subject policies and escalation rules are not written; `evaluate`, `overdue` and the
  holding statement are stubs. Blackouts ignore `scope` and `allow_essential` (stricter).
- The moderation reads behind `publish=` and `triage=` are still on no built path, so
  `tests/test_could_not_tell.py` does not list them.


## The staff screens, second half

Not run: tests are forbidden on this PC. `tests/test_staff_screens_2.py` collects only.
The screens were looked at in a browser on 127.0.0.1 with made-up data from a script
outside the repository: English dark, Arabic light, and a phone width.

Built in `ui/web/pages`: `accounts`, `chat`, `models`, `knowledge`, `voice`, `rules`,
`organisation` (members and roles, invitations, workspaces, settings, API keys),
`privacy` (with the audit record), and `more.js` with the parts they share. Thirteen
`ui.page.*` options are wired. One line of `app.js` changed: `/me` also marked
`/members` in the menu.

`more.js` keeps `LATER`, the changes with no handler: their buttons are not shown.
The test fails when a handler arrives, so that line is taken out. A provider's key,
a route and a cost limit have their forms ready behind it.

What the routes lack:

- WhatsApp, Instagram and Messenger have no route: no screen connects them, so no
  webhook address or word is shown.
- `x-apps` has no handler, so connecting an X account stays hidden. `x-accounts` gives
  no handle or name (the screen shows the end of the id). The X callback answers JSON,
  not a page.
- No route lists which members linked a chat app.
- `brand-voices` has no handler (words never to say stay hidden). No route tries a
  text or gives an example answer, and circuits have no preview: the screen writes the
  sentence itself. Block-list words cannot be listed or removed; content checks are
  shown only.
- No route lists permissions for a key, or says what a setting means.
- A privacy export and an audit export are files; `api.js` reads JSON only, so neither
  is offered. A correction needs its field names. Consents and deletion receipts are
  not shown (a consent lookup puts the person's identifier in the address).

## The staff screens, third part (screens-6)

No test run. Compile, collect-only, the catalogue check and `rules.py` only.

Built: the first-use page (`/onboarding`); accounts of the other networks; model provider,
route and limit forms; roles, workspaces, settings by name, a way of writing, word-list
entries, subjects, consents, correction, the export files (`download()` in `api.js`), the
settings file out and back, and a notice when a sign-in returns while signed out.

Looked at in a browser with made-up data: Arabic light wide, English dark wide and phone.
Pictures of first use, accounts, models and settings are in `ui-preview/staff-screens`.

Holds: opening the first-use page sends nothing; "hold" and "start" use the stop switch of
the whole organisation.

Open:

- `POST tenant/export` has no handler: its button is in `LATER`. There is no route that
  takes an organisation back in.
- A new organisation does not start held; the person presses "Hold everything" first.
- A sign-in return is kept in the tab's memory only: reloading loses it (the notice says so).
  X's callback is a `GET` of the API, so signed out it answers 401 with no page.
- No handler: change a member, send an invitation again, join requests, refuse a privacy
  request, remove a word list or a check policy.

## Old tests (test_j* to test_z*) read against the code after round 9

Compared by script, without running anything: imports and attribute names, call signatures,
patched names, wired option and profile option lists, removed strings and SQL fragments,
registry items added since main. No mismatch found, so no code or test changed. Return shapes,
call order inside a fake and numbers that depend on data were not checked.
The Arabic phone view of twelve staff pages had nothing to repair.

## The migrations played in load order (nothing run against a database)

work/sqlcheck/load.py (outside the repository) plays every migration into a model catalogue:
replace and drop rules, order of creation, ambiguous overloads, foreign keys, duplicate names,
result, comparison and argument types, shadowed names and enum values. It takes seconds and prints
nothing: no certain fault found after merging round9. Known and harmless: two released effect
functions list a status 'failed' that no row can have.
