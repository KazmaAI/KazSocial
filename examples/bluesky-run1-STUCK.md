# Where the developer guide did not say

The module is `examples/bluesky`. The check `python -m kazsocial.testing bluesky.network` reported `No problems. لا مشكلات.` The notes below are the places the guide was unclear, missing, or wrong. The stricter reading is the one I took when a sentence could be read two ways.

Both guides were used where this file names them: `docs/10-developer-guide.md` and the matching sections of `docs/10-developer-guide.ar.md`. The Arabic file has the same section headings. On the points below, the Arabic text does not resolve the gap unless the item says it does.

## 1. The copy command does not rename `PlacePort`

Section: "3. Start from the template", and `scripts/new_module.py`.

Expected: the command replaces the sample name `place`, including every sample class.

What it does: the script renames `PlaceNetwork`, `PlaceNote`, `PlaceSimulator`, `PlaceChannel`, and `PlaceChat`. It does not rename `PlacePort`. The copy contained `class PlacePort` and the adapter inherited it.

What I did: renamed that class to `BlueskyPort` in the copy. The starter in `templates/` was not edited.

## 2. The Arabic title the command writes is not Arabic

Section: "3. Start from the template". The guide says English and Arabic are equals.

Expected: a real Arabic title, or a prompt for one.

What it does: `scripts/new_module.py` sets the Arabic title to the platform name plus ` شبكة`. The copy said `bluesky شبكة`.

What I did: used `بلوسكاي` for the module, the network, and the profile.

## 3. The sample deletion trigger does not match the prose

Section: "Migrations, deletions, and private kinds". The same sentences are in the Arabic guide.

Expected: one rule. When `lifted_at` becomes non-null, the trigger returns and does not write the text back. A statement that sets `kind` alone still clears the copy. The trigger listens for both columns.

What the starter SQL does: `if TG_OP = 'UPDATE' and (NEW.lifted_at is not null or OLD.lifted_at is null) then return NEW`. On an update that sets `kind` while `lifted_at` is still null, `OLD.lifted_at is null` is true, so the function returns and does not clear the text. That is the case the prose says must run.

What I did: the trigger still says `after insert or update of kind, lifted_at`. The function returns without clearing only when `NEW.lifted_at is not null`. A kind-only update still clears the copy. The check passed with that function. I do not know whether the check looks at the function body or only at the column list.

## 4. The tombstone's columns are not listed

Section: the same deletion section. The handler is given `network`, `account`, `external_id`, `kind`, and `when`. The SQL sample updates every note for `NEW.tenant_id` and `NEW.account_id`.

Expected: the column names on `conv_network_deletions`, so the trigger can clear one object.

What I did: cleared every `bluesky_notes` row for that account, as the starter does. The handler stores nothing and raises `NotWired`. The guide says the trigger is the row change and the handler stores no content, so the raise is the starter's behaviour, not a wired deletion.

## 5. How to choose the private-kind id

Section: the same deletion section. The sample inserts one row into `conv_private_kinds` with a fixed uuid and the columns `id` and `kind`.

Expected: which columns are required, and how a second module should pick the uuid so it does not collide with the sample `00000000-0000-7000-8000-00000000f101`.

What I did: one row, columns `id` and `kind`, uuid `00000000-0000-7000-8000-00000000b510`, kind `bluesky.direct_message`. That kind is also in `INTERACTION_KINDS`. Mention and reply are public and are not inserted. The check passed.

## 6. A missing webhook header and an empty secret

Section: "The adapter, the secret, and HTTP". The Arabic guide says the same: a missing header is not equal to an empty secret. The function that follows treats `""` and whitespace as refused, and a non-empty string as not empty. It does not show a missing header.

Expected: a different result for a missing header than for a blank secret, and the name of Bluesky's header if Bluesky had an inbound webhook.

What the starter does: `headers.get("x-place-secret", "")`, so a missing header becomes `""` and `verify_webhook` returns `False`, the same result as a blank secret.

What I did: kept that shape, with the header name `x-bluesky-secret` that the copy command produced. Both a missing header and a blank secret return `False`. A non-empty header then raises `NotWired`. Bluesky's docs, as read on 17 December 2026, do not describe an inbound webhook, so this header is the starter's header, not a Bluesky header. See item 12.

## 7. The effect journal has no call in the guide or the starter

Section: "The effect journal, the permit, and the governor". The Arabic text matches.

Expected: the method a module calls so an outward action goes through the journal, the stop-all switch is checked, and an unknown outcome is reconciled instead of retried.

What the guide gives: the rule, and the statement that the adapter receives a `Permit` on `publish`, `reply`, `send_private`, and `delete` and does not construct one. The starter receives `permit` and discards it, then either raises `NotWired` or calls `HttpClientPort` and then raises `NotWired`. Neither guide names a journal method.

What I did: the same as the starter. Nothing is sent to Bluesky. I did not add a journal call, because I would have been inventing the API. The links point at `src/kazsocial/kernel/permit.py` and `src/kazsocial/modules/effects/permit.py`. I did not read those files. See the file list.

## 8. "A missing answer refuses" is not defined

Section: the same governor section.

Expected: what the answer is, which function returns it, and what the module must implement so the governor does not refuse.

What I did: declared `FLOORS` and `PUBLIC_ACTIONS`. There is no answer function in the starter. I did not add one.

## 9. `PROFILES` has no type and no module

Section: "Turning the module on". The Arabic sentence is "أضف صف `PROFILES` والملف `profiles/<id>.toml`".

Expected: the module to put the tuple in, and whether each item is an id, a path, or a `Declaration`.

What I did: `PROFILES = ("bluesky.profile",)` at the bottom of `kinds.py`, and the file `profiles/bluesky.profile.toml`. The check reported no problems. I cannot tell whether the check loaded the tuple. Until something reads it, the file may still be only an example, which is the state the guide describes before the tuple exists. I added the tuple anyway.

The sample profile's only setting is `place.reply.max_chars = 200` under a maximum of 500. I replaced that setting with the rate-limit settings, each under its maximum. The guide does not say the profile must keep a character setting.

## 10. The contract has no field

Section: "6. Publishing, versions, and frozen contracts". The Arabic guide also says the contract stays `draft` and does not name a field.

Expected: a key in `module.toml`, or another file, whose value is `draft`.

What I did: left `module.toml` as the starter shapes it: `version`, `kernel`, `layer`, `requires`, `prefixes`, `table_prefixes`. I did not invent a contract key. The package version is `0.1.0`. No path is wired, so the contract is not frozen.

## 11. Where a plugin records an SDK

Section: the same publishing section.

The English guide says to record the SDK in `sdk_homes` only if KazSocial's gate is the place that lists SDK homes, and that a package outside this repository is not scanned. The Arabic section I read does not mention `sdk_homes`. It says a package outside the repository is not scanned by that gate, and the import stays inside the method anyway.

Expected: one instruction, and the file a plugin edits if the record is required. `sdk_homes` is not in the starter. The gate file the English guide points at is under `src/`, which I was told not to read.

What I did: imported no third-party package. No Bluesky call is wired, so there is no method that needs an SDK. The posts guide says a real application should use an SDK from `atproto.com`. I did not open `atproto.com`. That host is outside the pages I was told to read.

## 12. Webhook or polling, and Bluesky does not say which shape KazSocial wants

Section: the task's build list, and the guide's checklist item 8 (refuse an empty webhook secret, HTTP only through `HttpClientPort`). The guide's own checklist does not say "choose webhook or polling". The starter has both `verify_webhook` and `fetch_new`.

Expected: how to declare that a network has no inbound webhook.

What I read on Bluesky's docs on 17 December 2026: Jetstream is a websocket the client opens. The page titled "Forwarding Jetstream to webhooks" tells that client to POST to some other system. I found no page that says Bluesky calls this module. The docs sitemap had no chat-API page. Direct messages are described in the privacy policy and the network-services privacy notice, not as an XRPC method list.

What I did: left `fetch_new` as the polling stub. It raises `NotWired`. `verify_webhook` still refuses an empty or blank secret, then raises `NotWired`. No websocket is opened. The private interaction kind is `bluesky.direct_message`. Sending one is `bluesky.direct_message.send`, which is held and raises `NotWired` through `send_private`. I did not invent chat method names.

## 13. One id in more than one registry

Section: "Ids, the manifest, and kinds". A public action id is also an action kind. A held id is also an option. The guide does not say whether one id may be in `HELD` and in `ACTION_KINDS`, or in `INTERACTION_KINDS` and `ACTION_KINDS`.

Expected: a yes or no, because the kernel gate this repository describes elsewhere refuses an id owned twice. I was told not to read that gate.

What I did: `bluesky.reply` is only an interaction kind. The outgoing reply is `bluesky.reply.send`, which is an action kind, a public action, and a held id. `bluesky.like` and `bluesky.follow` are the same three things. `bluesky.direct_message.send` is an action kind and a held id, and it is not a public action, because a direct message is not visible to the audience. The check reported no problems, so this load did not reject the overlap. A later gate might.

## 14. Like and follow have no port method

Section: "Options, settings, and ports". Publish, reply, and delete stay on `NetworkPort`. The starter's adapter methods are the only parameter list I had. The guide links `src/kazsocial/modules/conversations/ports.py` for the rest. I did not read it.

Expected: the method name for a like and a follow, if those actions are not `publish` or `reply`.

What I did: declared both as held public actions. No new port method. The adapter does not call Bluesky. The rate-limits page and the developer guidelines name likes and follows, which is why they are declared and held.

## 15. The port's parameter names are only in the starter and in `src/`

Section: testing, the row "wrong port signature / Use the port's parameter names".

Expected: the names, in the guide, so a developer who must not read `src/` can match them.

What I did: kept every `NetworkPort` method the starter implements, with the starter's parameter names. The check passed, so those names matched this install.

## 16. `OutboundRequest` may have more fields

Section: the HTTP sample. It constructs `OutboundRequest(method="POST", url=url, body=body, timeout_s=10.0)` and links `src/kazsocial/modules/security/ports.py`.

Expected: the full constructor, if headers or other fields are required.

What I did: used the sample. `publish` posts to `https://127.0.0.1/bluesky` through the client in `config["http"]`, then raises `NotWired`. A configured `secret` must be a `secret://` reference or `publish` raises `NotWired` before the request. The reference is not placed in the URL. The tests use a fake client.

## 17. The copy leaves the sample host in `http_call.py`

Section: the HTTP sample, and `scripts/new_module.py`.

Expected: the sample token `place` in `https://127.0.0.1/place` to be replaced, because the script's job is to replace the sample name.

What it does: the script replaces `place.` and `place_`, not the bare word `place`. `http_call.py` still demonstrates with `https://127.0.0.1/place`.

What I did: left that demo. It opens no socket. The adapter and its test use `https://127.0.0.1/bluesky`.

## 18. Settings do not say when the platform states no character maximum

Section: "Options, settings, and ports", and checklist item 6. The sample maximum is 500 characters.

Expected: what to declare when the platform pages do not state a text length.

What I did: no character setting. The posts page read on 17 December 2026 does not state one. Inventing 300, or keeping 500, would let a profile sit under a number the pages did not give. The settings that are declared are the numbers the rate-limits page does give: write points per hour (5000), write points per day (35000), HTTP requests per 5 minutes (3000), session creates per 5 minutes (30), session creates per day (300), and blob bytes (52428800). The profile sets each one lower. The image-size figure of 2000000 bytes appears only inside sample code on the posts page. I did not make it a setting.

## 19. Which Bluesky rules are floors, and which X rules to copy

Section: "2. Before you write code". The worked example lists X's floors (reply only after the person engaged, one reply per interaction, no uninvited mention, a DM only after the person wrote, no training on the platform's content) and then says to record this module's floors the same way.

Expected: "the same way" to mean either the same note format, or the same list of rules on every network.

What I did: treated "the same way" as the format: a `Declaration` in `FLOORS`, with the page and the date in the notes. I did not copy an X rule that the Bluesky pages do not state. In particular the pages I could read do not forbid training a model on public posts, do not require one reply per interaction, do not say to show the text before send, and do not say that an automated account must be labeled. Those are not floors.

The stricter Bluesky sentence is Developer Guidelines item 1.a: automated or bulk interactions that notify a person are spam, and the examples are a message, a follow, a like, and a reply. That is `bluesky.floor.no_automated_notify`. The four sends are held, which is stronger than "one reply after the person engaged". `bluesky.publish` is listed under `options_on` because a post that does not mention, reply, like, follow, or message is not one of those four. It is still bound by the spam, rate, and content floors. The stub raises `NotWired`, so the profile does not send anything.

Community Guidelines say they govern Bluesky, and that another application on the AT Protocol is governed by that application's own terms. This module acts on Bluesky. I treated the guidelines as binding. The other reading is that they do not bind a developer application. That sentence is ambiguous.

The visibility page says it recommends that apps respect the `!no-unauthenticated` label. A recommendation is not written as a rule. I made `bluesky.floor.honour_logged_out_label` a floor so a profile cannot turn it off.

## 20. Pages that were not fully readable

Section: "2. Before you write code", and the task's rule for a page that cannot be read.

| Page | What was missing | What I did |
|---|---|---|
| Government addendum, last updated 12 March 2025 | The numbered clauses had headings and no body in the extract | `bluesky.floor.government_addendum`. A government account is not run on the consumer terms alone. No government profile. |
| Network Services Privacy Notice, sections after the overview | Headings without body text | No extra floor from the missing body. The overview's public-post and private-message sentences are floors. |
| OAuth client page | The extract was too short to state a credential rule | No OAuth flow. A secret in config must be `secret://`. The password rule comes from the privacy policy, which lists a password as sensitive, and from Developer Guidelines item 6. |
| `api.bsky.app` rate limits | The page says the limits are generous and gives no number | No numeric setting for that host. |
| Post length | Not stated on the posts page | No character setting. See item 18. |
| Chat method names | No chat page in the docs sitemap | Kind declared, send held and unwired. See item 12. |
| https://bsky.social/about/support/developers | HTTP 404 | Nothing taken from it. |

`docs.bsky.app` responded with HTTP 308 to `https://bsky.network`. I read the pages there. I also read `https://bsky.network/sitemap.xml` so I could find the path after the redirect. I did not use another site.

## 21. The install command and the virtual environment

Section: "3. Start from the template".

The guide's pip line is `.venv\Scripts\python.exe -m pip install -e .`. This environment's `.venv` has no `pip` module. `uv` is installed. The guide also allows uv.

What I did: `uv pip install -e . --python .venv\Scripts\python.exe` and the same for `examples\bluesky`. That writes `examples/bluesky/kazsocial_bluesky_network.egg-info/`. The guide does not mention that directory. I added `.gitignore` so the artifact is not part of the module, and I did not commit it.

## 22. The check does not say whether Docker ran

Section: "4. Testing". Success is the line `No problems. لا مشكلات.` The command also printed `Checking the module on 127.0.0.1.` The guide says a Postgres container is created and removed, and that Docker must be able to run `pgvector/pgvector:pg18`.

Expected: a line that says the migrations were applied, or a non-zero exit when Docker is absent.

What I did: ran the command once. The exit code was 0 and the success line was present. I did not read `src/kazsocial/testing/network.py`, so I cannot confirm from the guide's text alone that a container was started. I am not reporting a container log I do not have.

## Files outside `examples/bluesky` that I read

I read these because the guide says to, or because the task says I may. I did not read `src/`, the repository `tests/`, `AGENTS.md`, `docs/06-architecture.md`, `docs/07-conventions.md`, or `docs/09-progress.md`.

- `docs/10-developer-guide.md`, the whole file.
- `docs/10-developer-guide.ar.md`, the headings, and the sections on the adapter and the secret, migrations and deletions, the effect journal, turning the module on, testing, and publishing. I did not read the rest of the Arabic file.
- `docs/08-modules.md`, lines 672–810: "X's rules as floors" and "Instagram, WhatsApp and Messenger as floors". I listed the headings of that file to find those lines. I did not read the other sections.
- `scripts/new_module.py`.
- `templates/network/pyproject.toml`.
- `templates/network/tests/test_module.py`.
- `templates/network/kazsocial_place_network/__init__.py`.
- `templates/network/kazsocial_place_network/module.toml`.
- `templates/network/kazsocial_place_network/kinds.py`.
- `templates/network/kazsocial_place_network/options.py`.
- `templates/network/kazsocial_place_network/settings.py`.
- `templates/network/kazsocial_place_network/ports.py`.
- `templates/network/kazsocial_place_network/checks.py`.
- `templates/network/kazsocial_place_network/http_call.py`.
- `templates/network/kazsocial_place_network/simulator.py`.
- `templates/network/kazsocial_place_network/adapters/__init__.py`.
- `templates/network/kazsocial_place_network/adapters/network.py`.
- `templates/network/kazsocial_place_network/migrations/0001_notes.sql`.
- `templates/network/kazsocial_place_network/profiles/place.profile.toml`.

The guide links these files under `src/` and I did not read them: `src/kazsocial/modules/conversations/ports.py`, `src/kazsocial/modules/security/ports.py`, `src/kazsocial/kernel/permit.py`, `src/kazsocial/modules/effects/permit.py`, `src/kazsocial/testing/network.py`, `src/kazsocial/testing/channel.py`, `src/kazsocial/modules/channels/ports.py`. The channel file does not apply to this network module. The others are the ones items 7, 14, 15, 16, and 22 would have needed if the starter and the check had not been enough.
