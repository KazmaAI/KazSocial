# Found by the first full test run, not repaired

## fix-rest2

- (no test) medium: a moderation rule added after a person approved is not judged at the hand-off;
  the earlier yes lets the reply go. On purpose (docs/progress-moderation-core.md). Repair: ask again.

## fix-rest7

No critical or high line is open. One high fault was repaired: an escalation reason quoting a person
outlived the erasure of their words (conversations 0072). All 23 new text columns have a decision.

- medium: test_conformance::test_every_network_module_matches_the_contract (networks.instagram). Cause:
  publish.image, .carousel, .story and mention.reply are declared WIRED but have no ACTION_METHODS entry,
  since no flow writes the content extra they need, so a flow cannot run them. instagram.private_reply is
  bound with role in_reply_to to send_private, whose parameter is conversation_external_id; the checker
  drops it, while the runtime passes the comment id there. Repair: have the flows write the extras and bind
  the four; give the private reply a role the checker accepts, in the contract, not in the checker's list.
- medium: test_mcp_policies::test_an_mcp_tool_is_found_by_its_own_id_and_is_otherwise_denied. Cause:
  agent/services/tools.py has _MCP = "agent.tools.mcp", while policies and governor.require_tool name MCP
  tools tool.mcp.<name>. No MCP tool can be allowed; it fails closed. Repair: use "tool.mcp" there (the
  three uses of _MCP, the fence source included).
- medium: test_no_x_names_below_networks::...closed_list. Cause: api/connect.py and api/handlers.py name
  _x_complete, x_records, x_auth, x_accounts, x_status; moderation/adapters/links.py holds "x.co".
  Repair: reach X through the registry by network id; let networks.x give its link hosts.
- low: test_x_adapters::test_adapters_import_only_the_core_and_ports and
  test_x_services::test_services_take_ports_never_adapters. Cause: network.py imports EVENT_EFFECTS and
  end_activity_subscriptions, and services/accounts.py the latter, from adapters/webhooks.py. Repair: move
  both to networks/x/ports.py (they need only the ports and kernel errors).
- test out of date: test_x_adapters builds_with_no_arguments[XdkApiClient], runs_only_the_named_methods,
  stub_bodies_only_raise_not_wired. The client now runs on its own pool (docs/progress-x-client.md). Repair:
  allow its __init__, list xdk_client and close, and skip private helper classes that have no base.
- test out of date: test_round9_inlet::test_stops_in_opposite_orders_do_not_deadlock. The advisory lock is
  taken inside kazsocial_hold_ids, so pg_stat_activity never shows pg_advisory_xact_lock. Repair: wait on
  query like '%kazsocial_hold_ids%'. With that change it passes: the lock order is right.
- test out of date: test_web_api_3 failed_wake and rule_route (500). Stand-ins: Approvals.decide lacks
  own_words, Policies lacks floors. Repair: give them both.
- test out of date: test_gaps_receive::test_a_poll_that_queues_for_the_database... The stand-in context has
  no tenant_id, which bind_log reads. Repair: pass a real Context.
- test out of date: test_conversations catalogue_counts (61, not 55) and
  every_draft_and_flow_method_raises_not_wired (no value for person_names). Repair: the new count and name.
- test out of date: test_platform_adapters (both, PostgresAuditLog). Its methods run while the option is
  not marked wired, sealing being unbuilt. Repair: record the running methods in the test, or mark it wired.
- test out of date: test_staff_screens_3 first_use_page. The try form's submit posts to /v1/agent/try, which
  sends nothing. Repair: add that address to what waits for a press, and look only outside the handlers.
- test out of date: test_staff_screens_3 account_of_any_network. The key fields are built from the server's
  list (type password when secret). Repair: assert that, not the two names.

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
  (test_round6_deploy.py) high, not verified: helm is not on this machine, so the chart was never
  rendered. Reproduce: install helm, `pytest tests/test_round6_deploy.py -k chart` with Docker.
  Repair: whatever it then shows. An outside database must be owned by the migrating role (pg_trgm).

Medium and low:

- (test_rules_core.py::test_what_counts_as_a_post_a_reply_and_a_private_message) medium:
  `governor/services/timing.py` `send_kind` counts an allowed `conversations.delete` as a post, so
  deletions use up `posts_per_hour`/`posts_per_day` and hold later posts (the delete itself skips
  quota and quiet hours). Repair: add it to `_UNCOUNTED`, not to `REMOVAL_ONLY_ACTIONS`.
- (test_webhook_secret.py) low: unconfigured X webhooks raise ConfigError, not False. The composed
  adapter refuses an empty or blank secret (401, or 503). Repair: return False with no signature
  header, before any lookup. All other checkers in that test pass.
- `test_every_error_code_in_kazsocial_has_a_message` low: `not_recorded` has no text in `MESSAGES`;
  add it in English and Arabic.
- `test_nothing_in_the_product_sends_a_message_or_records_an_incoming_one` test out of date: the desk
  and the outbox call `send_message` through the journal, so the stop switch holds it. Repair: expect
  those two callers, keep `record_message` at none, and name `ChannelPort.send_message` in section 5
  of both guides.
- `test_a_card_goes_out_inside_the_journal_and_without_a_permit` test out of date: the version
  stand-in lacks `needs_person=False`; with it the test passes.
- `test_a_summary_is_written_without_private_messages` test out of date: read `messages[1].parts[0]`,
  not `.content[0]`; with that it passes, so private words stay out.
- `test_the_run_loop_is_not_wired` low: `FlowService.send_times` is wired, public and has no option.
- `test_every_port_method_is_printed_with_its_parameters` test out of date: `NetworkPort.text_length`
  is a contract default, not an abstract method.
- `test_wiring_works_for_every_platform_adapter_option` test out of date: options anchored to a method
  are not adapter classes. Every class anchor passes. Repair: check class anchors only.
- `test_every_module_table_can_be_erased_from` low: `users` has a key in tenancy; the check reads
  identity's `alter table` alone. Repair `effective_table_bodies` use: judge a table where created.
- `test_a_floor_gets_a_proposed_action_and_answers_with_verdicts` low: guides omit
  `ProposedAction.subject_id`.
- `test_the_python_deletion_handler_raises_until_wired` test out of date: the starter clears text by
  `kazsocial_keep_copy`, not by a trigger on `conv_network_deletions`.
- `test_a_line_message_in_a_mode_that_is_not_text_is_read_for_withdrawals_only` test out of date:
  no reply token is `""` now, not None.
- `test_the_check_takes_a_module_whose_only_trigger_is_the_one_call` test out of date: the starter
  has its touch trigger too.
- `test_stream_intake_is_unwired` test out of date: streams are wired; a poll of one returns 0.
- `test_staff_screens.py` (three) test out of date: a fourth request (approved answer from a
  correction, no version to send), `download()` in api.js sends once with its own fetch, and more.js
  reads again on 412 or `version`.
- `test_whole_path.py` (six) test out of date: its member lacks `behaviour.manage`; with it all six
  pass, so the main path works.
- `test_x_ports_and_options.py` (three) low: three `x_quota_*` tables are not in the data model's
  count and have no record in `networks/x/ports.py`.
- `test_round6_poller.py` (rest1; five) test out of date: the stand-in contexts lack `trace_id` and
  `workspace_id`, which `bind_log` reads, so no stand-in poll starts. Real contexts have them; with
  them the two claim tests pass. The three others need the same.
- (no test) low: on a compose installation made before this fix and not yet at conversations/0069,
  the migrate step names the missing privilege, not `upgrade-roles.sql`.

## fix-rest4 (rest4, repair1, and the web approval of rest6)

Repaired: the first-reply script could not create its flow, and both guides printed an older script; the
guide now says a database made by hand needs `pg_trgm`. Critical and high: none found open in these.
No send outside the governed path: every place test_send_path names is a store's or vault's `delete`, an
X SDK call inside its adapter, or the governed deletion.

- low: test_round6b_desk::test_a_sent_card_whose_record_failed... Cause: clear_cards edits the same
  card twice (draft edited, then message gone). One card is sent and recorded once; no new message.
  Repair: close a card once per clean-up.
- low: test_line_example::test_the_whole_path (examples/line test_the_guides_webhook_example_runs_as_printed).
  Cause: the two guides' `python webhook-example` blocks differ in one comment, translated in the Arabic
  one. Repair: print the same comment in both.
- test out of date (web approval works): test_web_api_2 ...needs_the_drafts_version_in_if_match (500).
  Stand-in Approvals.decide lacks `own_words`. Repair: add it; the test then passes.
- test out of date: test_send_path, the two gates of send calls and action ids. New stores' `delete` calls
  and literals. Repair: exempt a `delete` by the NetworkPort signature (a network's needs four arguments;
  an SDK's one only under SDK_HOMES); name shared actions by constants in conversations/kinds.py.
- test out of date: test_send_path perform_network count. Deleting our own post is a second governed
  caller (FlowService._delete.act: governor, permit, effect journal). Repair: allow it by function name.
- test out of date: test_send_path subject_scoped_flow. `create` now asks behaviour.manage; pass a Context.
- test out of date: test_round4_approval switched_off_platform. With every chat app off the request waits
  in the web queue, on purpose (commit 1a3cbdf8); no card is sent. Repair: expect the same request from
  open_request, and the refusal from send_card only.
- test out of date: test_runtime_repair approval_card_not_sent_twice and desk_does_not_disclose. The
  stand-in version lacks `needs_person`. Repair: add it; both then pass.
- test out of date: test_runtime_repair stale_delivery. It sends version 2 without storing it, and the
  governor now reads the agent's mark from the stored version. Repair: store the version first.
- test out of date: test_runtime_repair composition_example_in_both_guides. Its _GuideRegistry lacks
  `streaming_channels`. Repair: add it.
- test out of date: test_agent_core secret_is_masked. The stored parameters now hold a UUID. Repair:
  json.dumps(..., default=str); the secret is masked and the test then passes.
- test out of date: test_audience_screens summary_without_private_messages. The stand-in model reads
  `ChatMessage.content`; the port's field is `parts`. Repair: read parts.

## fix-sweep (tests/test_could_not_tell.py)

All 24 sweep parts pass (run before the last merge of first-run-repairs; after it, the three paths were
walked once and the tables still name exactly the reads found). Repaired: a draft was made without a part
whose read failed (voice, subjects, knowledge, tools, the words a post answers); it is made later now.
Critical and high: none found open.

- medium, from reading, not reproduced: `knowledge/services/search.py` catches every KazSocialError from
  `embed`, a failed database read included, so the search goes on by words only and the draft is not marked.
  Claims are still checked. Repair: re-raise when `could_not_tell(exc)` and it is not a ConnectionError.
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
