# Guide answers (branch guide-answers)

The Settlement line each of the 57 `partly` guide items should now have.
docs/09-progress.md is not edited here.

## What changed

- `NetworkCapabilities.reply_window` has three states; `None` (not stated) is
  the default and only an explicit `False` means no window. The built-in X
  adapter, both starters and the Mastodon and Bluesky examples do not state
  it, because no page recorded in the repository says their platform has no
  window. An account whose window is `unknown` now cannot send privately on
  them. The example and starter tests that asserted `False` assert `None`.
- The starter channel simulator replaces a member's earlier link code.
- The starter network profile turns on `conversations.approval.reply`.
- `scripts/new_module.py` replaces whole tokens only.
- `scripts/gen_guide_contracts.py` writes every method of `ChannelPort`,
  `ChannelLinkStore` and `NetworkPort` into both guides.
- The `channels/ports.py` docstring says what is recorded today.

## Still open

- The channel webhook route and the `handshake` call (Slack 14).
- Organisation settings reaching an adapter (Slack 20, Mastodon 7).
- In `src/kazsocial/options/gates.py`: the argument types (Slack 8), the signed
  webhook requirement (Mastodon 5) and naming a bound action left off
  (Mastodon 11). The guides' "of the port's own types", "keep that refusal"
  and "each answer is the one reading the check accepts" are left as they were.

## Settlement

| Item | State | What the test proves, or what is missing | Test |
|---|---|---|---|
| Bluesky 1 | settled | The guide answers it and the named test runs the code. | test_floors_check_and_capabilities_answer_and_raising_is_refused |
| Bluesky 2 | settled | The guide answers it and the named test runs the code. | test_a_floor_gets_a_proposed_action_and_answers_with_verdicts |
| Bluesky 3 | settled | The guide answers it and the named test runs the code. | test_the_intake_word_is_in_kinds_and_in_capabilities |
| Bluesky 4 | settled | The guide answers it and the named test runs the code. | test_reconcile_raises_until_wired_and_then_returns_an_effect_result |
| Bluesky 5 | settled | Three-state `reply_window`, run through the real send path on a database. | test_only_an_explicit_false_means_no_reply_window, test_both_guides_tell_the_three_states |
| Bluesky 6 | settled | The guide answers it and the named test runs the code. | test_a_value_equal_to_the_maximum_is_allowed_and_a_greater_one_is_not |
| Bluesky 10 | advice, no code can prove it | The guide answers it. | - |
| Bluesky 11 | settled | The guide answers it and the named test runs the code. | test_the_contact_email_is_an_input_the_organisation_supplies |
| Bluesky 14 | advice, no code can prove it | The guide answers it. | - |
| Bluesky 15 | settled | The guide answers it and the named test runs the code. | test_the_python_deletion_handler_raises_until_wired |
| Bluesky 17 | settled | The guide answers it and the named test runs the code. | test_options_on_names_the_module_and_public_actions_and_no_table |
| Slack 1 | settled | The guide answers it and the named test runs the code. | test_slack_1_and_3_a_staff_channel_declares_no_floors |
| Slack 2 | settled | The guide answers it and the named test runs the code. | test_slack_2_the_sample_declaration_in_the_guide_builds |
| Slack 3 | settled | The guide answers it and the named test runs the code. | test_slack_1_and_3_a_staff_channel_declares_no_floors |
| Slack 4 | settled | The guide answers it and the named test runs the code. | test_slack_4_storage_is_required_for_tenants_and_an_unrequired_port_is_refused |
| Slack 6 | settled | The guide answers it and the named test runs the code. | test_slack_6_a_stub_send_card_raises_before_any_http |
| Slack 8 | partly | Pure and stub arguments are proved. Missing: the check passes a str for `connection`, an OutgoingCard for `message` and strings for `file` and `commands`, not the port's types (src/kazsocial/options/gates.py). | test_slack_8_the_check_calls_pure_methods_with_empty_values_and_stubs_with_real_ones |
| Slack 9 | settled | The guide answers it and the named test runs the code. | test_slack_9_a_missing_or_blank_header_is_false_and_never_not_wired |
| Slack 10 | settled | The guide answers it and the named test runs the code. | test_the_copy_replaces_whole_sample_tokens_and_keeps_the_hyphenated_header |
| Slack 11 | settled | The guide answers it and the named test runs the code. | test_slack_11_a_correct_signature_is_accepted_and_the_check_allows_it |
| Slack 12 | settled | The guide answers it and the named test runs the code. | test_slack_12_a_stale_timestamp_returns_false |
| Slack 13 | settled | The half about a platform's floor is advice. | test_slack_13_the_security_verifier_compares_in_constant_time |
| Slack 14 | partly | The guides say the route is not wired. Missing: the channel webhook route and the handshake call. | test_slack_14_the_webhook_route_is_not_wired_and_the_guides_say_so |
| Slack 15 | settled | The guide answers it and the named test runs the code. | test_slack_15_a_staff_webhook_needs_no_intake |
| Slack 16 | settled | The guide answers it and the named test runs the code. | test_slack_16_a_stub_names_no_host_and_the_runtime_passes_no_endpoint |
| Slack 17 | settled | The guide answers it and the named test runs the code. | test_slack_17_the_default_timeout_is_the_one_the_guides_name |
| Slack 18 | settled | The guide answers it and the named test runs the code. | test_slack_18_a_value_equal_to_a_stated_maximum_is_allowed |
| Slack 19 | advice, no code can prove it | The stated code lifetime is tied by test_slack_19_the_stated_code_lifetime_is_the_stores. | - |
| Slack 20 | partly | Waiting on branch org-settings: no call gives an adapter the organisation's setting. | - |
| Slack 22 | settled | The guide answers it and the named test runs the code. | test_slack_22_verify_webhook_receives_the_resolved_secret |
| Slack 23 | settled | The guide answers it and the named test runs the code. | test_slack_23_inputs_is_a_top_level_key_and_the_channel_starter_has_none |
| Slack 24 | settled | The guide answers it and the named test runs the code. | test_slack_24_the_starter_simulator_replaces_the_earlier_code, test_the_production_store_replaces_the_earlier_code |
| Slack 25 | settled | The guide answers it and the named test runs the code. | test_slack_25_the_card_carries_buttons_and_the_desk_stores_the_draft, test_a_send_that_raises_is_recorded_as_the_guides_say |
| Slack 26 | settled | The guide answers it and the named test runs the code. | test_only_the_pure_methods_of_a_staff_channel_answer, test_the_check_refuses_the_wrong_choice_for_parse_and_register |
| Slack 27 | settled | The guide answers it and the named test runs the code. | test_a_card_goes_out_inside_the_journal_and_without_a_permit, test_a_staff_send_that_asks_for_a_permit_is_refused, test_nothing_in_the_product_sends_a_message_or_records_an_incoming_one |
| Slack 28 | settled | The guide answers it and the named test runs the code. | test_the_desk_stores_no_inbound_text, test_nothing_in_the_product_sends_a_message_or_records_an_incoming_one |
| Slack 29 | settled | The guide answers it and the named test runs the code. | test_a_channel_starter_declares_no_number_and_an_undeclared_one_is_refused |
| Slack 31 | settled | The guide answers it and the named test runs the code. | test_a_channel_profile_lists_the_channel_and_no_table |
| Slack 32 | settled | The guide answers it and the named test runs the code. | test_a_notice_is_what_the_guides_say |
| Slack 33 | settled | The guide answers it and the named test runs the code. | test_titles_and_notices_need_arabic_and_notes_do_not |
| Slack 34 | settled | The guide answers it and the named test runs the code. | test_the_kernel_range_is_checked_against_the_kernel_not_the_package |
| Slack 36 | settled | The guide answers it and the named test runs the code. | test_every_port_method_is_printed_with_its_parameters |
| Slack 37 | settled | The guide answers it and the named test runs the code. | test_a_channel_needs_row_security_and_none_of_the_network_rows |
| Slack 39 | advice, no code can prove it | The guide answers it. | - |
| Mastodon 2 | settled | The guide answers it and the named test runs the code. | test_the_check_calls_a_stub_with_realistic_arguments |
| Mastodon 3 | settled | The guide answers it and the named test runs the code. | test_not_wired_carries_the_class_option_id |
| Mastodon 4 | settled | The guide answers it and the named test runs the code. | test_accept_challenge_and_receive_answer_and_never_raise_not_wired |
| Mastodon 5 | partly | Missing: the check still asks for SIGNED_WEBHOOK when the class option is wired, even for a network whose intake is not webhook (src/kazsocial/options/gates.py). | - |
| Mastodon 7 | partly | Waiting on branch org-settings. | - |
| Mastodon 8 | settled | The guide answers it and the named test runs the code. | test_the_token_reference_reaches_the_vault_through_the_composition_config |
| Mastodon 11 | partly | The guides and the starter profile are fixed. Missing: the check does not name a bound action whose option the module's own profile leaves off. | test_the_starter_profile_turns_on_every_bound_action_and_an_off_one_is_refused |
| Mastodon 12 | settled | Reading the platform's page first is advice. | test_the_connect_methods_may_be_wired_once_their_parameters_are_known |
| Mastodon 13 | settled | The guide answers it and the named test runs the code. | test_intake_keeps_one_thread_per_account_and_the_send_uses_it |
| Mastodon 14 | settled | The guide answers it and the named test runs the code. | test_the_simulator_and_adapter_open_no_socket_and_loopback_needs_allow_private |
| Mastodon 23 | settled | The guide answers it and the named test runs the code. | test_the_copy_replaces_whole_sample_tokens_and_keeps_the_hyphenated_header |
| Discord 10 | settled | Both signing adapters are wired; the older line that called them stubs is out of date. | test_discord_10_the_security_verifier_covers_both_algorithms_and_never_raises |
| Discord 23 | settled | Not a gap: both guides exist and carry the same contract rows. Close it. | test_the_guide_contract_tables_match_the_code |
