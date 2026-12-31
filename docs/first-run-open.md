# Found by the first full test run, not repaired

## fix-rest2

Settled on branch `fix-rest2` (31 Dec 2026): the moderation rule added after a
person approved is now detected at the hand-off and the same words are asked
again under a new request. See "Settled by `fix-rest2`" below.

## fix-rest7

No critical or high line is open. One high fault was repaired: an escalation reason quoting a person
outlived the erasure of their words (conversations 0072). All 23 new text columns have a decision.

- `test_every_network_module_matches_the_contract`: the code was wrong (medium). The four publish and mention options are stubs, because no flow writes their extra. The private reply binds `reply_privately` with role `in_reply_to`, so the comment id is still what is sent. WhatsApp `send_private` still refuses with no recipient; that was already there.
- `test_an_mcp_tool_is_found_by_its_own_id_and_is_otherwise_denied`: the code was wrong (medium). Policies name `tool.mcp.<name>`. A tool is allowed by that name and denied without a matching policy.
- `test_no_module_below_networks_x_names_x_in_a_closed_list`: the code was wrong (medium). The web asks the network the module declares, by its id. `t.co` and `x.co` come from networks.x. The addresses answer as before.
- `test_adapters_import_only_the_core_and_ports`: the code was wrong (low). `EVENT_EFFECTS` lives in the X ports. The account service already took `end_activity_subscriptions` from there.
- `test_adapter_builds_with_no_arguments`, `test_the_xdk_client_runs_only_the_named_methods`, `test_adapter_stub_bodies_only_raise_not_wired`: the test was out of date. The client may construct, and `close` and `xdk_client` run. A private helper with no base is not a stub.
- `test_stops_in_opposite_orders_do_not_deadlock`: the test was out of date. It waits on `kazsocial_hold_ids`. The lock order is unchanged.
- `test_a_failed_wake_does_not_fail_the_approval` and `test_a_rule_route_gives_the_service_only_the_rights_held`: the test was out of date. The stand-ins take `own_words` and `floors`. The refusal and the rights are unchanged.
- `test_a_poll_that_queues_for_the_database_is_not_a_failure_of_its_account`: the test was out of date. The stand-in is a real context. The waits are unchanged.
- `test_conversations_catalogue_counts` and `test_every_draft_and_flow_method_raises_not_wired`: the test was out of date. 61 python options and 21 tables. `person_names` shares the message option. `advance_approvals` runs and has no option of its own.
- `test_every_adapter_is_a_stub_raising_its_option` and `test_stub_constructors_and_bodies_are_the_adapters_own`: the test was out of date. Audit append, query, head, verify and export run. Seal still raises NotWired. The option stays a stub.
- `test_opening_the_first_use_page_changes_nothing`: the test was out of date. `/v1/agent/try` waits for a press. Opening the page still sends nothing.
- `test_an_account_of_any_network_is_connected_renewed_and_disconnected`: the test was out of date. Key fields come from the server, and a secret is a password field.

## Parts 1 and 6 of the first run: rank not decided yet

Settled below. Nothing in this list is still open.

## Settled by later-1

- `test_the_withdrawal_is_stored_with_the_note`: the code was wrong (high). The account was closed only after the journal finished, so a worker that died there left it connected, and it could still be polled and asked. The close now happens first, and a note that is not yet applied cannot be used, renewed, polled or sent from.
- `test_a_refusal_after_the_approval_is_told_to_staff[floor]` and `test_every_gate_is_asked_again_after_the_wait[floor]`: the test was out of date. Staff are told the floor's title and its id, in both languages. The test requires that.
- `test_a_flow_the_database_would_refuse_is_refused_in_words`: the code was wrong (medium). The words for a missing policy, person, circuit, workspace or member were never defined, so the database's own error came back. They are sentences in both languages now.
- `test_the_card_of_a_gone_message_is_replaced[edited]`: the code was wrong (low). An edited draft queued a clean-up and also closed the card, so the chat was edited twice. One card is sent and recorded once. A card that has a clean-up is replaced once.
- `test_arabic_text_is_folded_before_a_name_is_read`: the test was out of date. Folding maps Arabic-Indic digits to western digits, and a stop word, a search and a stored name use that same fold, so they do not differ. The name is still a name.
- `test_the_guide_names_every_networkport_parameter_and_outbound_field`: the guide was wrong (low). `ProposedAction.subject_id` was missing. Both languages name it.
- `test_the_five_guide_sentences_agree` and `test_slack_1_and_3_a_staff_channel_declares_no_floors`: the test was out of date. Both guides say a staff channel declares no network id, no interaction kind and no floor. The test requires those sentences, and a declared floor is still refused.
- `test_the_first_reply_script_runs_with_that_owner`: the test passes. `Off: knowledge uploads` is a warning that uploads need a file store and a scanner. The script still replies and exits 0.
- `test_the_limit_holds_while_organisations_claim_at_once`, `test_one_busy_organisation_leaves_places_for_another`, `test_an_adapter_transaction_inside_a_held_turn_does_not_deadlock`, `test_an_adapter_queuing_for_the_database_is_not_a_failure`, `test_a_stopped_poll_that_never_asked_runs_again_soon`, `test_a_finished_poll_is_looked_at_when_it_is_next_due`: the test was out of date. The stand-in contexts lacked `trace_id` and `workspace_id`, which a log line reads. The limits and the lock assertions are unchanged.
- `test_setting_up_shows_unknown_where_a_part_is_missing`: the code was wrong (medium). One step that could not be answered failed the whole page. That step is unknown now, and the page still answers.
- `test_services_take_ports_never_adapters`: the code was wrong (low). The account service imported a helper from the webhook adapter. The helper lives in the X ports now.
- `test_a_typed_message_shows_the_answer_its_sources_and_the_reason`: the test was out of date. The answer and its source are there. The stand-in has no voice, so a person is told why, in both languages. The test requires that reason.
- `test_service_and_eval_stubs_raise_declared_ids` and `test_options_anchored_to_methods_raise_their_own_id`: the test was out of date, then the code. Built methods (a corrected reply, policy history, Web Risk, circuits, occasions, the try) are declared wired. A sync helper with no context is not a stub. An async generator counts as async.
- `test_there_are_callable_stub_options`: the test was out of date. 131 callable stubs remain, and each is still called.
- `test_every_service_method_is_async_and_not_wired[ApprovalPolicyService]` and `[NotificationService]`: the test was out of date. History, floors and telling staff an approval moved are wired.
- `test_the_runtime_binds_one_desk_per_connection` and `test_the_runtime_reads_a_stored_connection_through_the_store_reader`: the test was out of date. The stand-in registry lacked `streaming_channels`. The desk assertions stay.
- `test_the_worker_runs_the_private_text_cleanup`: the test was out of date. Content limits run before erasing, as the erase record says. The three jobs are still those methods.

## fix-rest3 (rest3 and rest5, and the poll tests of rest1)


Repaired: a new compose installation failed at conversations/0069 (the owner may not make pg_trgm);
`deploy/postgres/init/01-roles.sh` and `upgrade-roles.sql` make it now. Critical: none left known.

- `test_the_chart_runs_the_migrate_job_before_anything_serves`,
  `test_the_charts_job_settings_migrate_a_database`
  (test_round6_deploy.py): settled. Both pass with Helm 4.3.3 (25 Dec 2026). An outside database
  must be owned by the migrating role (pg_trgm).

Settled:

- `test_what_counts_as_a_post_a_reply_and_a_private_message`: the code was wrong (medium). A deletion was counted as a post. It is in `_UNCOUNTED`, not in `REMOVAL_ONLY_ACTIONS`, so it does not fill a cap or delay a later post. It still needs its own approval and the stop switch still holds it.
- `test_an_empty_secret_refuses_every_webhook`: the code was wrong (low). An X signature with no header, or an adapter that has no database, routes or vault, returns false before any lookup.
- `test_every_error_code_in_kazsocial_has_a_message`: the code was wrong (low). `not_recorded` now has its sentence in English and Arabic.
- `test_nothing_in_the_product_sends_a_message_or_records_an_incoming_one`: the test was out of date. It now expects the desk and the outbox, still expects no `record_message`, and both guides name `ChannelPort.send_message` in section 5.
- `test_a_card_goes_out_inside_the_journal_and_without_a_permit`: the test was out of date. The version stand-in now has `needs_person=False`. The journal and the missing permit stay asserted.
- `test_a_summary_is_written_without_private_messages`: the test was out of date. It reads `messages[1].parts[0]`. Private words still have to stay out.
- `test_the_run_loop_is_not_wired`: the test was out of date. `send_times`, `set_send_time` and `take_back` share `flows.reply_now`, and `advance_approvals` is a step of `flows.run`. A method with no such option still has to raise `NotWired`.
- `test_every_port_method_is_printed_with_its_parameters`: the test was out of date. `NetworkPort.text_length` is a contract default. Dropping it from the printed block still fails.
- `test_wiring_works_for_every_platform_adapter_option`: the test was out of date. It checks class anchors only. Every class anchor still has to build.
- `test_every_module_table_can_be_erased_from`: the test was out of date. It judges a table where that module created it. A table with no primary key is still refused.
- `test_a_floor_gets_a_proposed_action_and_answers_with_verdicts`: the guides already name `ProposedAction.subject_id` in both languages. The test passed.
- `test_the_python_deletion_handler_raises_until_wired`: the test was out of date. It requires `kazsocial_keep_copy`. The handler still raises `NotWired`.
- `test_a_line_message_in_a_mode_that_is_not_text_is_read_for_withdrawals_only`: the test was out of date. No reply token is `""`. The message is still withdrawals only.
- `test_the_check_takes_a_module_whose_only_trigger_is_the_one_call`: the test was out of date. It allows the starter's touch trigger and still refuses any other trigger or function.
- `test_stream_intake_is_unwired`: the test was out of date. A poll of one stream account returns 0 and does not ask for an adapter.
- `test_a_decision_carries_the_version_that_was_on_the_screen`, `test_an_unknown_outcome_is_said_and_not_repeated`, `test_a_change_made_elsewhere_reads_again`: the tests were out of date. The correction save has no version, `download()` is the second single fetch, and a 412 or a `version` code reads again.
- `test_the_whole_path`: the test was already up to date. The member has `behaviour.manage`. All six passed.
- `test_table_options_are_exactly_the_x_tables_of_the_data_model`, `test_catalogue_counts`, `test_every_x_table_has_a_matching_record`: the code was wrong (low). The count is 30, and `x_quota_entries`, `x_quota_reads` and `x_quota_policies` have records.
- `test_round6_poller.py`: the test was already up to date. The stand-ins have `trace_id` and `workspace_id`. The file passed.
- (no test) low: on a compose installation made before this fix and not yet at conversations/0069, the migrate step names the missing privilege, not `upgrade-roles.sql`.

## fix-rest4 (rest4, repair1, and the web approval of rest6)

Repaired: the first-reply script could not create its flow, and both guides printed an older script; the
guide now says a database made by hand needs `pg_trgm`. Critical and high: none found open in these.
No send outside the governed path: every place test_send_path names is a store's or vault's `delete`, an
X SDK call inside its adapter, or the governed deletion.

Settled:

- `test_a_sent_card_whose_record_failed_is_recorded_later_and_cleared`: the code was already right. A card that has a clean-up is closed once. The test passed.
- `test_the_whole_path` (the LINE guide block): the guide was wrong (low). Both guides now print the same comment in the webhook example.
- `test_a_web_approval_needs_the_drafts_version_in_if_match`: the test was out of date. The stand-in `decide` takes `own_words`. The version check stays.
- `test_send_path`: the test was out of date, and the shared action ids are named once. A store `delete` is exempt by the port's four arguments, and an SDK `delete` of one argument only under `SDK_HOMES`. `perform_network` is allowed from `FlowService._delete.act` and `_deliver.act`. A subject flow is still refused, now with a member who may manage behaviour. The ids live on the conversations ports, because another module may import only those ports, and `kinds.py` uses the same names.
- `test_a_switched_off_platform_does_not_hold_the_others`: the test was out of date. With every chat app off, the same request waits and only `send_card` refuses.
- `test_an_approval_card_is_not_sent_twice_and_a_stop_sends_none` and `test_the_desk_does_not_disclose_a_draft_to_unrelated_staff`: the test was out of date. The version stand-ins have `needs_person=False`.
- `test_a_stale_delivery_is_reconciled_and_not_sent`: the test was out of date. Version 2 is stored before it is sent.
- `test_the_composition_example_in_both_guides_runs`: the test was out of date. The stand-in registry has `streaming_channels`.
- `test_a_tool_argument_that_is_a_secret_is_masked_before_it_is_stored`: the test was out of date. `json.dumps` uses `default=str`. The secret still must not appear.
- `test_a_summary_is_written_without_private_messages`: the test was out of date. It reads `parts`. Private words still have to stay out.

## fix-sweep (tests/test_could_not_tell.py)

All 24 sweep parts pass (run before the last merge of first-run-repairs; after it, the three paths were
walked once and the tables still name exactly the reads found). Repaired: a draft was made without a part
whose read failed (voice, subjects, knowledge, tools, the words a post answers); it is made later now.
Critical and high: none found open.

- `test_a_failed_read_neither_ends_nor_releases_nor_sends`: the test was out of date. `get_account` reads `kazsocial_platform_noted`, so the sweep names that function. The same reads stay gates or asides. Part 1 of each phase passed, faults included. The unread note that `embed` swallows a failed database read was not what failed, and it was left.
- settled 31 Dec 2026 on branch `fix-rest2`: the failed read behind `embed` is re-raised and no longer
  silently degrades to words-only search. See "Settled by `fix-rest2`" below.
- low: the sweep is slow, about 5 minutes a part and over an hour for 12 parts one after another.
  Run the 24 parts side by side, each with its own database (`-k "approved-reply and part2of8"`).

## Settled by later-4

- `test_an_approval_that_expired_while_suspended_stays_expired`: the test was out of date.
  Starting the organisation again closes the request and the card, so the presser is told the card
  is not open. The request stays expired and nothing is sent. The test requires that refusal.
- `test_a_reviewer_suspended_after_the_card_cannot_approve`: the test was out of date.
  `tenant_ids` includes the platform tenant, which has no owner, so the lookup raised KeyError
  before the reviewer was suspended. The test suspends the reviewer only where both roles exist.
  A suspended reviewer still cannot approve, and is told their membership is not active.
- `test_a_stale_delivery_is_reconciled_and_not_sent`: the test was out of date. It sent a version
  the store did not hold. The test stores that version first, and a stale delivery is still not sent.
- `test_an_approval_card_is_not_sent_twice_and_a_stop_sends_none`: the test was out of date. The
  stand-in version lacked `needs_person` and `person_reason`. With both, one card is sent, and a
  stop sends none.
- `test_the_desk_does_not_disclose_a_draft_to_unrelated_staff`: the test was out of date. The same
  stand-in lacked `needs_person` and `person_reason`. Unrelated staff still receive no draft.
- `test_the_composition_example_in_both_guides_runs`: the test was out of date. Its registry lacked
  `streaming_channels`. Both guides already print the same example, and the test still runs it.
- `test_every_table_has_a_resource_or_a_reason`: the code was wrong. Six tables had no resource and
  no reason: `approval_closure_notices`, `approval_policy_changes`, `approval_policy_steps`,
  `approval_step_claims`, `channel_streams`, `conv_connect_attempts`. Each now has a reason in
  `INTERNAL_TABLES`.
- `test_a_sign_in_is_finished_only_by_who_began_it_in_that_session`: the test was out of date. Its
  clock was fixed when the file was imported, so a sign-in expired later in the day. Expiry is
  measured from the moment the test runs. A late finish is still refused, and only the person who
  began it in that session can finish it.

## Settled by later-5

- `test_every_network_module_matches_the_contract`: the check was wrong (medium). It called WhatsApp `send_private` with `person-harbour`. The adapter accepts only a user id or a phone number, and that refusal is right; the template is not looked at until the address matches. A module may declare one made-up address as `fixtures.ADDRESS`. A module that declares none is still sent `person-harbour` or `thread-harbour`. A send that sends nothing still fails. The account the check sends from, when an address is declared, is the one `SIGNED_WEBHOOK` already names.

## Settled by `fix-rest2` (31 Dec 2026)

Two medium items from this file, fixed test-first on branch `fix-rest2` (from `main`).

- **A moderation rule added after approval no longer rides the old yes (fix-rest2).**
  The outgoing moderation rules now carry one change time:
  `ModerationStorePort.outgoing_rules_changed_at` (the greatest `updated_at` of the
  active before-publish policies, active blocklists and their entries; Postgres
  implementation in `moderation/adapters/store.py`). The governor compares it with the
  newest `approve` decision on the request (`Governor._moderation_basis_changed`, a
  private cross-module helper like `_a_person_approved`).
  - On the approved-resume path, before the send is claimed, `FlowService._publish_approved`
    detects the change, marks the cards unsent, supersedes the approved-but-unclaimed
    request and opens a new person request (`Governor._reask_after_rule_change`), then
    raises `approval.replaced`, which keeps the run waiting. The worker sends the new
    card; approving it sends the same words once.
  - The shared hand-off `Governor.recheck` stops a moderation ASK that the old approval
    would otherwise have covered, so direct and recovery paths cannot send under the new
    rule either. A failed read raises and the work retries; it never reads as unchanged.
  - Test: `tests/test_private_approval.py::test_a_moderation_rule_added_after_approval_is_asked_again`
    (fails on `main` with the reply sent; passes after the fix, including the second
    approval and exactly one send). The two new reads are recorded as GATE reads in
    `tests/test_could_not_tell.py` (`approved-reply` send table).
- **A failed read behind the embedding call is no longer swallowed (fix-sweep).**
  `knowledge/services/search.py` caught every `KazSocialError` from `embed` and degraded
  to words-only. It now re-raises when `could_not_tell(exc)` and the error is not a
  `ConnectionError`; a missing model (`NotWired`) and an unreachable model still fall back
  to words. The agent's per-part wrapper already turns the propagated read failure into a
  held, retried knowledge part. Tests:
  `test_a_failed_read_behind_embedding_is_not_swallowed_into_words_only` and
  `test_a_model_connection_failure_still_falls_back_to_words` in
  `tests/test_knowledge_core.py`.

Tests on this PC (Python 3.12 venv, Docker pgvector): the new tests and the affected
suites, then the whole runner. On 1 Jan 2027
`python scripts/run_tests.py --together 8` reported **5,442 passed, Clean** (33 parts;
the 96 schema tests and the 15 Helm tests included). The first full run found one real
gate miss in this branch's first fix — the new Governor helper was public where the
service-stub gate expects a private helper — corrected in `a31c8cf4`; its other two misses
were the `openssl` binary missing from the runner's `PATH` (the Discord example's
signature test and `test_http_client.test_tls_is_verified`), supplied by
`C:\Program Files\Git\usr\bin`. The clean second run had uv, Helm 4.3.3 and OpenSSL on
`PATH`. The branch is not merged; pushing and the January Linux-CI pull request wait for
the owner's go-ahead.
