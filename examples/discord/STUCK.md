# Where the developer guide left me stuck

Each item is marked **guide** (KazSocial's documentation or tools should answer
it) or **platform** (only Discord can answer it). Nobody was at the keyboard,
so every unclear point took the stricter reading.

## Items

### 1. Which capabilities the enum has (guide)

- **Section:** the guide's "Ids, the manifest, and kinds" (section 3) and the
  channel starter's `kinds.py`.
- **Expected:** a list of `Capability` members so a new chat app can declare
  what it really supports.
- **Did:** the starter uses only `Capability.BUTTONS` and `Capability.WEBHOOKS`,
  and the guide links to `src/kazsocial/modules/channels/ports.py`, which the
  brief did not let me read. Discord has buttons, select menus, modals,
  threads, files, reactions and edits. I declared only the two capabilities the
  starter names, because I could not verify the other members exist.

### 2. The ChannelPort surface is only in the template (guide)

- **Section:** "The adapter, the secret, and HTTP", and section 5, "A staff
  channel".
- **Expected:** the guide would list the `ChannelPort` methods as it lists the
  `NetworkPort` methods.
- **Did:** it does not. I used the method names in
  `templates/channel/kazsocial_desk_channel/adapters/channel.py`. I could not
  read the port itself. Which methods a staff channel must implement, and
  which are optional, is therefore unknown.

### 3. Linking a member has no method and no store interface (guide)

- **Section:** section 5, "A staff channel".
- **Expected:** the guide names `PostgresChannelLinks` and `ChannelLinkStore`
  and says the second redeem fails. I expected the store's methods, or the
  `ChannelPort` method that links a member.
- **Did:** neither is documented. I wrote `links.py` with `LinkCodes`
  (`issue`/`redeem`) and `hash_code`, used it in the simulator, and stored the
  hashed code and the linked member in `discord_link_codes` and
  `discord_links`. The shared production store is unused.

### 4. A button's id field is called `payload`, not `custom_id` (guide)

- **Section:** the guide's card walkthrough in section 4 and section 5.
- **Expected:** the guide calls the value a component's custom id, so I
  expected a `custom_id` field.
- **Did:** `Button` has `label`, `payload`, `style`, `url`. I discovered that
  by introspecting the installed class at runtime, which is not a file read.
  I use `button.payload`, and the Discord payload field stays `custom_id`.

### 5. A card has no field for the draft id or the version (guide)

- **Section:** section 5: "The card records `draft_id`, `version`, and
  `buttons`."
- **Expected:** `OutgoingCard` would carry a draft id and a version, or the
  guide would say where they come from.
- **Did:** the documented `OutgoingCard` fields are `title`, `body`, `locale`,
  `facts`, `buttons`, `text_fallback`, `image_ref`, `thread_ref`, `expires_at`.
  Nothing carries a draft or version. I put the binding in each button's
  payload (`kazsocial:<draft>:<version>:<approve|reject>`) and refuse a card whose
  buttons disagree or carry no version. The footer of the sent message shows
  the draft and version.

### 6. The item type of `parse_webhook` is not documented (guide)

- **Section:** section 3's pure-method table and section 5.
- **Expected:** the record a channel webhook parser returns, as
  `ReceivedInteraction` is documented for a network.
- **Did:** the guide only says `parse_webhook` returns `()` when there is
  nothing to read. I defined `DiscordDecision` in `ports.py`. Its docstring
  says it is not a stored row, because the guide's record rule only names a
  table for records that are table rows. If a channel parser must return a
  shared type, mine is wrong.

### 7. No path from a decision to the governor (guide)

- **Section:** section 5: "The decision is a row the governor already owns.
  Your adapter does not tally it."
- **Expected:** the method or flow that hands a component decision to the
  governor.
- **Did:** not described. `parse_webhook` reads the decision (draft, version,
  approve or reject) and returns it. Nothing in the guide shows how it reaches
  the governor, so nothing here does.

### 8. `acknowledge`'s reference and answer are not documented (guide)

- **Section:** the channel template's `acknowledge(ctx, connection,
  callback_ref, text=None)`.
- **Expected:** what `callback_ref` is (interaction id, token, or both) and
  what the method must return.
- **Did:** Discord requires an initial response within 3 seconds (Receiving
  and Responding). The guide does not say how `acknowledge` maps to it, so it
  stays `NotWired` and is recorded as a stub.

### 9. The "secret" is Discord's public key (guide and platform)

- **Section:** "The adapter, the secret, and HTTP".
- **Expected:** the guide says the channel receives the secret as an argument.
  Discord signs interactions with Ed25519 using the application's **public
  key**, which is not a secret.
- **Did:** I treat the resolved public key (hex) as the `secret` argument. An
  empty, blank or `secret://` value is refused. Where the key should live is
  not said: I documented it as a vault-resolved value, and the adapter never
  stores it.

### 10. Which crypto library is allowed (guide)

- **Section:** the third-party rule in section 1, and the signature check in
  section 3.
- **Expected:** the guide would name a permitted way to check Ed25519, or a
  KazSocial helper.
- **Did:** it names none. The environment has no `nacl` and no `cryptography`.
  I wrote a pure-Python Ed25519 verifier in `ed25519.py` with `hashlib` only,
  and cross-check a signature with OpenSSL in a test when OpenSSL is present.

### 11. What a `connection` holds (guide)

- **Section:** every `ChannelPort` method takes `connection`.
- **Expected:** a record for the connection: webhook URL, token reference,
  chat id.
- **Did:** the guide never defines it. `send_card` ignores it, takes the
  endpoint from the adapter config and the optional token reference from
  `token_ref`.

### 12. Storing the bot token (guide)

- **Section:** section 5: "secrets through the vault", and "The access
  token's reference".
- **Expected:** the channel equivalent of the network account's token path.
- **Did:** the guide's token path is written for a network account. For a
  channel I resolve a config `token_ref` through `SecretStorePort.resolve` and
  `reveal`, and put it only in the Authorization header. Nothing stores the
  token or the reference in a row.

### 13. `INTAKE` and a webhook (guide)

- **Section:** section 5: "A staff channel does not set `INTAKE`", and
  section 3's intake table, where a webhook calls `verify_webhook` then
  `receive`.
- **Expected:** an explanation of how an interaction webhook arrives when no
  intake is declared.
- **Did:** I left `INTAKE` unset as instructed. The channel's `parse_webhook`
  reads a verified body, but nothing declares that the runtime calls it.

### 14. Discord's PING is not a handshake (platform and guide)

- **Section:** `handshake` in the pure-method table.
- **Expected:** Discord sends a `POST` PING (`type: 1`) and wants a PONG, not
  a GET challenge.
- **Did:** `handshake` returns `None`, and `parse_webhook` ignores a PING.
  How a PING is answered is not documented for a channel. `accept_challenge`
  does not exist on `ChannelPort`.

### 15. Signature timestamp tolerance (platform)

- **Section:** "The webhook header".
- **Expected:** Discord's replay window.
- **Did:** Discord's pages state no tolerance. I verify the signature over the
  timestamp exactly as sent and invent no window. A stale timestamp helper is
  mentioned by the guide, but no number exists to compare against.

### 16. Rate limits have no fixed numbers (platform)

- **Section:** "Add a setting with a maximum only when the platform states the
  number."
- **Expected:** a per-route number.
- **Did:** Discord says rate limits vary and must not be hard-coded; it gives
  50 requests per second only as a bot global limit, and interaction endpoints
  are exempt from it. I declared no rate setting, read `Retry-After` on a 429,
  and never retry.

### 17. Governor settings for a channel profile (guide)

- **Section:** "Turning the module on": "A profile that turns a network on
  must set `governor.circuit.default` and `governor.public_approval`."
- **Expected:** the same rule for a channel that sends approval cards.
- **Did:** the guide says only "a network", and the channel starter's profile
  sets neither. I followed the starter. The Company profile here carries only
  `governor.public_approval`, so the add keeps it and writes neither key.

### 18. `options_on` for a channel with table options (guide)

- **Section:** "`options_on` for a wired option that is not a public action."
- **Expected:** whether table options belong in a profile's `options_on`.
- **Did:** the guide says a table option stays out, but the starter lists only
  the channel id. I listed only `discord.channel`.

### 19. Adding to an organisation without a database (guide)

- **Section:** "Adding a module to an organisation that has a profile."
- **Expected:** a real `query`/`write` against the organisation's database.
- **Did:** the guide's own example fakes `query` with the profile's settings
  text. I followed it: the test adds `discord.channel` to a Company-profile
  organisation through `add_module` and asserts no governor key is rewritten.
  It does not open a database.

### 20. The endpoint of a wired send (guide)

- **Section:** section 5: "Keep the sample loopback URL. Do not address the
  platform's host from a stub."
- **Expected:** the URL a wired send uses.
- **Did:** I kept the loopback URL as the default and made `endpoint` a config
  key. The simulator only answers `https://127.0.0.1/`, and nothing calls
  Discord.

### 21. The check requires `NotWired` for a card the adapter refuses (guide)

- **Section:** section 3, "The adapter, the secret, and HTTP", and section 4's
  problem list.
- **Expected:** a refusal (an unbound card) would be a clear value or its own
  error.
- **Did:** `python -m kazsocial.testing` reported "raised ValueError, not
  NotWired" for `send_card`. The check accepts only an answer or `NotWired`,
  so an unbound card now raises `NotWired`, even though the method is wired
  for a bound card. The guide's problem table does not mention this case.

### 22. A privacy policy has no place in a module (guide)

- **Section:** the checklist and the module layout.
- **Expected:** a place for the privacy notice Discord's Developer Terms and
  Policy require.
- **Did:** TERMS.md records the duty. The module ships no privacy policy,
  because the guide gives a module no place for one.

### 23. The Arabic guide was not needed (not a gap)

Both guides are translations of one text; I read the English one and did not
read `docs/10-developer-guide.ar.md`. Nothing here depends on the language of
the guide.

## Since this record

The approval desk now sends and reads Discord's cards. Items 5, 6, 7, 8 and 20
are settled: a button's `custom_id` is the desk's payload unchanged,
`parse_webhook` returns `IncomingMessage`, `ApprovalDesk.receive` records the
decision and calls `acknowledge`, and a card is posted to the member's direct
message under the config key `api_base`.

## Scope

- I did not update `docs/09-progress.md`, though the repository's agent
  instructions ask for it, because the brief for this task says to change no
  file outside `examples/discord/`.

## Files outside examples/discord I read, and why

Repository files:

- `docs/10-developer-guide.md` - the guide this task is built from.
- `docs/08-modules.md`, lines 700-809 only - the two sections the guide links
  to for worked floor examples: "X's rules as floors" and "Instagram, WhatsApp
  and Messenger as floors".
- `templates/channel/` - all 17 files of the channel starter the guide tells me
  to copy: `.gitignore`, `pyproject.toml`, `tests/test_module.py`, and the
  `kazsocial_desk_channel/` package (`module.toml`, `kinds.py`, `options.py`,
  `settings.py`, `ports.py`, `profiles.py`, `profiles/desk.profile.toml`,
  `checks.py`, `http_call.py`, `simulator.py`, `adapters/channel.py`,
  `migrations/0001_chats.sql`, and the two `__init__.py` files).
- `scripts/new_module.py` - the copy command the guide names.

I read no `src/` file, no `tests/` file, no `docs/06`, `docs/07`, `docs/09`,
`docs/reviews`, and no other `examples/` folder. `AGENTS.md` was part of the
session instructions, not read as a file.

Public Discord pages (the brief allows these, and only these):

- discord.com/developers/docs/policies-and-agreements/developer-terms-of-service
- support-dev.discord.com/hc/en-us/articles/8563934450327-Discord-Developer-Policy
- discord.com/developers/docs/interactions/overview
- discord.com/developers/docs/interactions/receiving-and-responding
- discord.com/developers/docs/components/overview
- discord.com/developers/docs/components/reference
- discord.com/developers/docs/resources/message
- discord.com/developers/docs/topics/rate-limits

Runtime inspection, no file read: I listed the fields of the installed
`Button`, `OutgoingCard` and `SentMessage` classes, and the setting keys of the
installed Company profile, because the guide does not document them.
