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

Nobody has looked at these closely. Treat each as high until somebody has. The poll queue
(tests/test_round6_poller.py) and the web approval (tests/test_web_api_2.py) are being looked at now.

- `test_the_guide_names_every_networkport_parameter_and_outbound_field` (test_doc_paths.py:91): AssertionError: ('ProposedAction', 'subject_id')
- `test_the_five_guide_sentences_agree` (test_doc_paths.py:200): AssertionError: assert 'For a channel, declare no network id.' in '# B
- `test_the_card_of_a_gone_message_is_replaced[edited]` (test_gaps_staff.py:107): ValueError: too many values to unpack (expected 1)
- `test_a_flow_the_database_would_refuse_is_refused_in_words` (flow_sql.py:109): psycopg.errors.ForeignKeyViolation: insert or update on table "flows" 
- `test_slack_1_and_3_a_staff_channel_declares_no_floors` (test_guide_answers_slack_a.py:332): AssertionError: ('en', 'A staff channel declares no floors (section 5)
- `test_the_first_reply_script_runs_with_that_owner` (test_owner_without_superuser.py:112): AssertionError: Off: knowledge uploads. they need a file store and a m
- `test_the_limit_holds_while_organisations_claim_at_once` (test_round6_poller.py:60): assert 0 == 64
- `test_one_busy_organisation_leaves_places_for_another` (test_round6_poller.py:89): KeyError: 'busy'
- `test_an_adapter_transaction_inside_a_held_turn_does_not_deadlock` (context.py:76): AttributeError: 'types.SimpleNamespace' object has no attribute 'tenan
- `test_an_adapter_queuing_for_the_database_is_not_a_failure` (context.py:76): AttributeError: 'types.SimpleNamespace' object has no attribute 'tenan
- `test_a_stopped_poll_that_never_asked_runs_again_soon` (context.py:76): AttributeError: 'types.SimpleNamespace' object has no attribute 'tenan
- `test_setting_up_shows_unknown_where_a_part_is_missing` (test_web_api_4.py:179): assert (500 == 200)
- `test_services_take_ports_never_adapters` (test_x_services.py:136): AssertionError: ('kazsocial.modules.networks.x.services.accounts', 'ka
- `test_a_typed_message_shows_the_answer_its_sources_and_the_reason` (test_evaluation.py:46): assert ((Citation(kind=<CitationKind.KNOWLEDGE_CHUNK: 'knowledge_chunk
- `test_service_and_eval_stubs_raise_declared_ids` (answers.py:75): AttributeError: 'NoneType' object has no attribute 'actor'
- `test_options_anchored_to_methods_raise_their_own_id` (answers.py:75): AttributeError: 'NoneType' object has no attribute 'actor'
- `test_there_are_callable_stub_options` (test_people_services.py:158): AssertionError: assert 131 >= 150
- `test_every_service_method_is_async_and_not_wired[ApprovalPolicyService]` (context.py:67): kazsocial.kernel.errors.NotPermitted: You do not have permission to do
- `test_a_refusal_after_the_approval_is_told_to_staff[floor]` (test_private_approval.py:290): AssertionError: ['Reply only after the person engaged [x.floor.engaged
- `test_every_gate_is_asked_again_after_the_wait[floor]` (test_private_approval.py:893): AssertionError: Reply only after the person engaged [x.floor.engaged_f
- `test_a_finished_poll_is_looked_at_when_it_is_next_due[after]` (context.py:76): AttributeError: 'types.SimpleNamespace' object has no attribute 'trace
- `test_a_finished_poll_is_looked_at_when_it_is_next_due[during]` (context.py:76): AttributeError: 'types.SimpleNamespace' object has no attribute 'trace
- `test_the_withdrawal_is_stored_with_the_note[lost]` (test_round9_guard_said.py:73): AssertionError: assert 'connected:false' == 'disconnected:true'
- `test_the_withdrawal_is_stored_with_the_note[answered]` (test_round9_guard_said.py:73): AssertionError: assert 'connected:false' == 'disconnected:true'
- `test_the_runtime_binds_one_desk_per_connection` (__init__.py:435): AttributeError: '_Registry' object has no attribute 'streaming_channel
- `test_the_runtime_reads_a_stored_connection_through_the_store_reader` (__init__.py:435): AttributeError: '_Registry' object has no attribute 'streaming_channel
- `test_the_worker_runs_the_private_text_cleanup` (test_runtime_composition.py:194): assert (<bound metho...17A471C0F20>>) == (<bound metho...17A471C0F20>>
- `test_a_web_approval_needs_the_drafts_version_in_if_match` (test_web_api_2.py:159): assert 500 == 200
- `test_arabic_text_is_folded_before_a_name_is_read` (test_x_query.py:39): AssertionError: assert ('123',) == ('١٢٣',)
