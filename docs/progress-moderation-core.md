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
- A floor's words are judged again at every decision and recheck; a changed
  version is judged again. Nothing is cached.
- A floor clears only when the text is all the draft sends: no version extras.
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

## Still open

- Run the tests in January.
- Step 7 of the governor is unchanged: any before-publish policy still refuses
  every send, now that such a policy can be saved. It does not call
  `check_before_publish` and matches no blocklist there.
- Nothing calls the new services yet; no composition root builds them.
- `moderation.flagged` is not written. `policies.override` (no audit port),
  `triage_account`, `blocklists.import_file`, the link checkers, vendor
  classifiers and bot scoring stay stubs. All three link checkers are outside
  vendors whose terms are not read; a link rule therefore holds any draft with
  a link.
- Saving policies and lists checks no permission: the caller must.
- The pattern detector finds no names or postal addresses.
- The floors judge the reply's words alone, without the conversation:
  `no_forward_chat` and `no_general_assistant` are the weakest.
- The composition's model is the drafting one; if it does not route by role,
  the moderation call fails and a person decides.
