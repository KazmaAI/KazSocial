17 Dec 2026: verify_webhook checks the v0 HMAC, and send_card posts to the simulator on 127.0.0.1. The gaps below are unchanged.
17 Dec 2026: demos no longer run at import, so the runtime can construct this adapter. The gaps below are unchanged.

# Where the developer guide did not say what to do

The module is a Slack staff channel under `examples/slack`. The check
`python -m kazsocial.testing slack.channel` ended with `No problems. لا مشكلات.`
The gaps below are the places the guide was unclear, missing, or wrong.
The stricter reading is what the code does.

## Guide against guide

1. Section 2 says to record floors in `kinds.py`, with the page and the date
   in the declaration notes. Section 5 says a staff channel has no floors of
   its own. Checklist item 4 says to declare floors, and also says that a
   channel declares no network id. Expected: one sentence that says whether
   Slack's rules become `FLOORS` ids. Did: no `FLOORS` tuple. The rules are
   in `TERMS.md`. The check accepted the empty `kinds.py`.

2. Section 2 says the X section of `docs/08-modules.md` shows the note
   format. That section is a markdown table. The date is a paragraph above
   the table. It is not a `Declaration` whose notes contain a URL. Expected:
   one sample declaration. Did: page and date in `TERMS.md`, and in the
   notes of `slack.message.max_chars`. No declaration, because of item 1.

3. The channel starter's `kinds.py` says floors of staff chat belong to the
   channel the organisation already uses. Section 2 does not say "except a
   staff channel". Expected: section 2 to point at section 5. Did: followed
   section 5 and the starter.

4. "Require only the modules whose ports you import." The channel starter
   requires `storage`, and this module imports no storage port. The
   migration references `tenants`, which the starter's `requires` line is
   the only hint will exist. Expected: whether `storage` stays when no
   storage port is imported. Did: kept `storage`, `channels`, and
   `security`, as the starter has them.

5. The problem table lists `no floors` and `no network id` without saying
   they are network-only. Section 5 tells a channel to have neither. A
   channel that follows section 5 would look like it fails those rows.
   Expected: the table to name which rows apply to a channel. Did: followed
   section 5. The check did not print those rows.

6. "An approval card is a message with buttons. Sending it still goes
   through `HttpClientPort`." The starter's `send_card` deletes its
   arguments and raises `NotWired`. It does not call HTTP and it has no
   buttons. Expected: which of the two is the rule. Did: `send_card` calls
   `post_json`, then raises `NotWired`. The body is the draft id, the
   version, and the text, separated by newlines. There is no button JSON.

7. The guide lists every `NetworkPort` parameter. It does not list
   `ChannelPort` methods or their parameter names. The list is only in the
   starter. Expected: a parameter list, as for `NetworkPort`. Did: kept
   every starter signature. `src/kazsocial/modules/channels/ports.py` was not
   opened.

8. The guide says a platform method raises `NotWired`, including when the
   check calls it with empty arguments. It does not show those arguments.
   `verify_webhook` is also required to return false for an empty secret.
   Expected: the exact call, and whether any other return is allowed.
   Did: false for an empty secret or a blank Slack header value, `NotWired`
   otherwise. `src/kazsocial/testing/channel.py` was not opened. The check
   passed, which does not show which arguments it used.

9. The prose says a missing header raises `NotWired` and an empty or blank
   header value returns false. The starter never reads a header. Expected:
   the prose or the starter. Did: the prose, with Slack's real header names.

10. The sample header is `x-place-secret`. The copy command rewrites the
    bare word `place`, so the copy says `x-slack-secret`. The guide also
    says not to invent a header name the platform does not use. Slack uses
    `X-Slack-Signature` and `X-Slack-Request-Timestamp`. Expected: the sample
    not to teach a header name. Did: replaced the rewritten sample name with
    Slack's two headers. Lookup is case-insensitive, because Slack says the
    letter case must not be assumed.

11. A correct Slack signature cannot be accepted. Returning true from
    `verify_webhook` is the thing the check refuses, and a channel has no
    `floors`, `check`, or `capabilities` that are allowed to return.
    Expected: how a stub refuses a bad signature without accepting a good
    one. Did: once the secret and both headers are non-blank, the method
    raises `NotWired`. It never returns true. HMAC is not computed.

12. The five-minute replay check is on the verification page as the example
    recipe. Calling it from `verify_webhook` and returning false would be a
    return the check might forbid. Expected: whether a stale timestamp
    returns false or raises. Did: `timestamp_within_window` is a pure
    function and is not called from the port. A stale but non-blank request
    raises `NotWired`. It is not accepted. It is also not distinguished
    from an unwired request.

13. Constant-time compare is called a best practice on the same page. The
    stricter reading makes it a floor. It is not executed, because the port
    never compares. Expected: whether a best practice is a floor, and where
    the compare lives while the method must raise. Did: recorded it as a
    floor in `TERMS.md` and did not compare.

14. Slack's Events API requires the `url_verification` challenge to be
    echoed with HTTP 200. The guide says `accept_challenge` stays unwired
    when there is no handshake. Slack has a handshake, and the channel port's
    method is `handshake`, not `accept_challenge`. `handshake` is not in the
    list of methods that may return. Expected: whether a channel may return
    the challenge. Did: `handshake` raises `NotWired`. The challenge is not
    echoed.

15. `INTAKE` is specified in the network part of the guide (`polling`,
    `stream`, or `webhook`), and `capabilities` repeats it. The channel
    starter has no `INTAKE` and no `capabilities`. Slack can use HTTP
    request URLs or Socket Mode. The Socket Mode comparison page was not
    opened. Expected: whether a staff channel sets `INTAKE`. Did: set
    neither. The strict reading of the unread comparison is HTTP, not a
    websocket. The check did not ask for `INTAKE`.

16. The sample posts to `https://127.0.0.1/place`, rewritten to
    `https://127.0.0.1/slack`. The guide says not to invent a chat API.
    Slack's method is `POST https://slack.com/api/chat.postMessage`.
    Expected: whether a stub may name that URL. Did: kept the sample host.
    Nothing is addressed to `slack.com`.

17. `timeout_s=10` is the sample. Slack does not state it. Expected: leave
    the sample or drop an invented timeout. Did: kept 10.

18. "When the platform states no maximum, do not declare a setting. Do not
    invent a number." Slack states several figures that are not hard
    ceilings: tier limits written as "1+", "20+", "50+", and "100+"; one
    message per second per channel with unpublished bursts; "several
    hundred" messages per minute; 4,000 characters "for best results";
    truncation past 40,000; `markdown_text` at 12,000. Expected: which
    figure is the setting. Did: one setting, `slack.message.max_chars`,
    maximum 4000, the stricter reading of the recommendation. No rate
    setting, because the burst ceiling is not a number.
    `another_post_allowed` refuses a second post in the same second. The
    adapter does not call it. No clock port is named, and the stub never
    finishes a post, so it has no count. Two `send_message` calls in one
    second both reach `HttpClientPort` and then raise `NotWired`.

19. The starter declares `link.code_minutes` with maximum 30. Slack does not
    state that number. The same guide says not to invent a number. Expected:
    keep the starter's bound or delete it. Did: kept 30, and the profile
    value 10. The setting notes say Slack did not state it.

20. The guide does not say how the adapter reads the installed setting. A
    profile may set fewer than 4000 characters. The pure function uses the
    declared maximum, so a lower profile value is not applied. Expected: the
    call that returns the applied value. Did: enforced the maximum only.

21. The `chat.postMessage` page says "characters" and does not say code
    points, graphemes, or bytes. Expected: the unit. Did: Python `len`
    (code points).

22. A secret is a `secret://` reference, and it is never a setting. The
    starter's `verify_webhook` receives `secret` and tests that string for
    emptiness, which is the resolved value, not the reference. Expected:
    which of the two the method receives. Did: the emptiness check uses the
    argument, as the starter does. `slack_installs.signing_secret_ref` may
    be empty or a `secret://` reference. The resolved secret is not a column,
    not a URL, and not a body. `is_vault_reference` answers for the stored
    form.

23. "Plain text the organisation types, such as a monitored contact address,
    is a tenant setting" with no maximum, and its id goes in the profile's
    `inputs`. The sample profile has no `inputs` key. The guide does not say
    whether a Slack staff channel has such a text (team id, channel id).
    Expected: the `inputs` shape and whether this channel has one. Did: no
    extra setting and no `inputs` key. Inventing one would make install
    refuse until it was filled.

24. The production link store is `ChannelLinkStore`. The guide does not list
    its methods. It says the simulator is not that store, a code works once,
    and a code seen twice links nobody. The sample `issue_code` always
    returns the literal `one-time` and overwrites the previous member.
    Expected: whether a second issue replaces the member, and how to call
    the real store. Did: did not call `ChannelLinkStore`. The simulator still
    returns `one-time`. A second issue while that code is outstanding fails.
    The second redeem fails. Codes are not a table. There is no clock, so
    `code_minutes` is not enforced here.

25. The sample card is a string. The task requires the card to be bound to
    the draft version shown. The guide never names `draft_id`, `version`,
    `action_id`, or a Block Kit button. Button-element limits were not
    opened. They are product docs, not the terms pages. Expected: the card
    fields. Did: `send_card` requires a non-blank `draft_id` and a non-blank
    `version`, or it raises `NotWired` before HTTP. The simulator's `shown`
    returns `shown` only for that pair and writes no decision. `update_card`
    stays `NotWired`, so a shown card is not rewritten to another version.
    The body has no buttons. That is the open gap: the guide requires
    buttons and does not name their schema.

26. `parse_webhook`, `register_commands`, and `acknowledge` stay `NotWired`.
    A staff command, an alert delivery, and a button press all need one of
    those to be real. The guide says not to wire a platform call, and it
    never says how a command arrives if parsing must raise. Expected: which
    channel methods may answer without being "wired". Did: only the pure
    functions answer. No command is parsed. No alert is delivered. No button
    press is read.

27. The journal section is written around `NetworkPort.publish`, a permit,
    and `reconcile`. The channel starter's send methods take no permit, and
    there is no `reconcile`. Expected: whether a staff send receives a
    permit. Did: no `Permit` is constructed. The adapter does not call
    `EffectService`. It assumes KazSocial journals, as the guide says KazSocial
    calls `perform`.

28. The proven-contracts list names "the data fence" and does not say what a
    channel does with inbound Slack text. Expected: a rule for text that
    arrives from Slack. Did: nothing is parsed and nothing is stored as
    something a member said. The `body` column from the starter remains.
    No path writes a Slack message into it.

29. Checklist item 6 says "Add settings with a maximum." Item 2 of the
    settings section says not to invent a number. Both can be true only when
    the platform states a maximum. The starter adds a number Slack does not
    state. See item 19.

30. The profile sample sets 200 under a maximum of 500, and 10 under 30.
    It does not say whether a value equal to the maximum is "past" it.
    Did: `slack.message.max_chars` is 4000 in the profile and 4000 in the
    setting. The check accepted it.

31. A pure-function option (`slack.card.version`) and the two table options
    are not in `options_on`. The guide says to turn on the module id and
    each public action that is not held, and to leave a table option out.
    It does not say whether a pure function is a public action. Did: only
    `slack.channel` is on. The check accepted that. Held ids are omitted,
    as the starter omits them. No public action is declared. A staff command
    is not described as an action kind.

32. The sample profile has one notice, and `source` points at
    `src/kazsocial/modules/channels/ports.py`. The guide does not say what
    `source` must be, or whether a second notice is allowed. Did: kept that
    notice, extended its English and Arabic text, and added a second notice
    whose source is the verification page. The check accepted both.

33. The guide says English and Arabic are equals in every title, message,
    and page. The starter's notes and comments are English only. Expected:
    whether notes must be bilingual. Did: titles and profile notices in both
    languages. Notes and comments in English, as the starter does.

34. `module.toml` says `kernel = ">=0.1,<1"`. The editable install reported
    `kazsocial==0.0.0`. `0.0.0` is not in that range. The check still loaded
    the module and reported no problems. Expected: the range to be checked,
    or the starter's range to match the package. Did: left the starter range.
    This was not read from `src/`. It is the installer output.

35. The guide's own check does not look at Slack. A module that kept the
    rewritten header `x-slack-secret`, sent no version, and declared no
    character maximum would still be able to pass, as far as the printed
    steps show. The steps that ran were: module loaded, profiles validated,
    migrations applied, row security checked. Deletion behaviour was not
    printed, which matches "a network module only". Expected: the check to
    notice a staff-channel rule the guide itself states (empty secret, card,
    one-time code). Those are covered by this package's tests, not by the
    check.

36. The guide links `docs/04-decisions.md` for a frozen contract's decision
    number, `docs/06-architecture.md` for the kernel, and the port files
    under `src/` for `OutboundRequest`, `NetworkPort`, `ChannelPort`, and
    `Permit`. None of those were opened. The starter omits the contract
    keys, so the module stays `draft`. The field lists in the guide were
    enough for `OutboundRequest`. They were not enough for `ChannelPort`
    (item 7) or for `ChannelLinkStore` (item 24).

37. The network sample migration and the network sample profile are linked.
    They were not opened. The channel starter has its own migration and
    profile, and those are the files the copy command filled in. If the
    network sample has a rule the channel sample lacks, it is not in this
    module.

## Slack pages that do not settle the code

38. Mutual TLS is an alternative to the signing secret. The page does not
    say a staff app must use it. Did: signing secret only.

39. The marketplace guidelines are written for a listed app. The API Terms
    say commercial distribution needs the Marketplace or a separate
    agreement, and that an application for one organisation is outside that
    rule. This package is a staff channel for the organisation that installs
    it. Marketplace listing sizes, support deadlines, and install-count
    minimums were not applied. The security rules on that page (verify
    requests, store tokens, least privilege, no LLM training) were applied
    as floors.

40. Unverified, because the page was not opened: Marketplace Agreement,
    Security Review, Brand Guidelines, Privacy Policy, Acceptable Use
    Policy, Partner Terms, Customer Terms of Service, the HTTP-versus-Socket
    Mode comparison, and Block Kit button limits. The strict reading is in
    `TERMS.md`: do not commercially distribute, do not use Slack marks, do
    not open a websocket, do not invent a button schema.

## Files outside `examples/slack` that were read

Read on purpose:

- `docs/10-developer-guide.md`, the whole file. The task says to use it.
- `docs/10-developer-guide.ar.md`, not the whole file. A search found the
  channel section, then lines 540–667 were read (the end of the testing
  section, section 5, section 6, and the checklist). They match the English
  guide on those points. The rest of the Arabic file was not compared.
- `scripts/new_module.py`, the whole file. The guide links it. It was read
  so the copy command's replacements were known before the copy.
- `templates/channel/`, every file the copy uses, including
  `templates/channel/.gitignore`. The guide says to start from that starter.
- `docs/08-modules.md`, lines 672–851. The guide names "X's rules as floors"
  and "Instagram, WhatsApp and Messenger as floors". The read was 180 lines
  from line 672, so it continued into "X tables, table by table" through
  the `x_threads` row. Those table decisions were not used. A staff channel
  does not add an `x_` table.

Not read, though the guide links them: `docs/06-architecture.md`,
`docs/04-decisions.md`, `src/kazsocial/modules/security/ports.py`,
`src/kazsocial/modules/conversations/ports.py`,
`src/kazsocial/modules/channels/ports.py`, `src/kazsocial/kernel/permit.py`,
`src/kazsocial/modules/effects/permit.py`, `src/kazsocial/testing/network.py`,
`src/kazsocial/testing/channel.py`, and the network starter files under
`templates/network/`. The task forbids `src/`, `docs/06`, and `docs/09`.
`docs/04` is not in the allowed list. Nothing under `examples/` was opened
except the files this work created. `AGENTS.md` was not opened.
`tests/` was not opened.

The only network reads were the Slack pages named in `TERMS.md`.
