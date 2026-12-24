17 Dec 2026: fetch_new and reply talk to the simulator on 127.0.0.1. The gaps below are unchanged.
17 Dec 2026: demos no longer run at import, so the runtime can construct this adapter. The gaps below are unchanged.

# Where the module guide did not say what to do

This commit settles items 1, 2, 3, 4, 5, 7, 11, and 17.

The check `python -m kazsocial.testing bluesky.network` ended with `No problems. لا مشكلات.` The choices below are the ones the guide did not settle. The stricter reading is the one in the code, except where the check command contradicted the prose. In that case the check won, because the task was to run it until it reported zero problems.

## 1. `floors` and `check` must answer, and must also raise

Section "The effect journal, the permit, and the governor" says the module must implement `floors` and `check` so each floor returns a verdict. `allowed` false refuses. An exception is not a pass. If `check` raises, including `NotWired`, the governor denies because it could not read the rules.

Section 4's problem table says `returned instead of raising NotWired` means: raise `NotWired` from the stub. The same section says a stub raises `NotWired` when the check calls it with empty arguments.

Expected: a verdict type, and `floors` and `check` returning verdicts.

What happened: the check printed

```text
problem: bluesky.network: kazsocial_bluesky_network.adapters.network:BlueskyNetwork.check: returned instead of raising NotWired
problem: bluesky.network: kazsocial_bluesky_network.adapters.network:BlueskyNetwork.floors: returned instead of raising NotWired
what to do: Raise NotWired(option_id) from every stub method.
```

What I did: `BlueskyNetwork.floors` and `BlueskyNetwork.check` raise `NotWired`. The verdicts are `FloorVerdict` in `checks.py`. Tests call `proposal_verdicts` directly. The governor still cannot read them through the port, which is the outcome the prose says is a denial. I could not satisfy both sentences.

## 2. The verdict has no class and `proposed` has no shape

Same section. It names `allowed` and says an empty tuple allows. It does not name a class, a constructor, or the fields of `proposed`.

Expected: the type `check` returns, and how a floor sees the action.

What I did: a local `FloorVerdict` with `id`, `allowed`, and `notes`. The proposal is a mapping with flags I invented (`action`, `person_initiated`, `bulk`, `guidelines_ok`, `copyright_ok`, `report_path`, `consent`, `image_bytes`, and others). Those names are not in the guide. They are unused by the port, because of item 1. I did not open the `NetworkPort` file the guide links. This task forbids `src/`.

## 3. Intake has no field

Section "The adapter, the secret, and HTTP" says the stored intake is one of polling, stream, or webhook. It does not say which attribute, column, or registry holds that word.

Expected: a place the check would read.

What I did: `INTAKE = "polling"` in `kinds.py`. The check never mentioned it.

Bluesky's account API is HTTP, so a later `fetch_new` would poll. The firehose and Jetstream are websockets the module would open, which the guide calls a stream. `https://bsky.network/docs/jetstream-webhooks/` is the process calling Discord or another URL. Bluesky does not call the module. There is no documented inbound header. I did not invent one. `verify_webhook` treats no headers as absence (`NotWired`), an empty or blank value as an empty secret (`False`), and a non-empty value as not a signature (`NotWired`). `accept_challenge` stays unwired.

`scripts/new_module.py` rewrites the sample header `x-place-secret` into `x-bluesky-secret`. Leaving that name would invent a header. I removed it.

## 4. `reconcile` returns a word, and a stub raises

The same journal section says `reconcile` returns done or refused. The stub section says a stub raises `NotWired`, and this task says to wire nothing that calls Bluesky.

Expected: one of those two.

What I did: `reconcile` raises `NotWired`, like the starter. The check accepted that. It does not return done or refused.

## 5. `capabilities` has no return

The method list gives `capabilities(ctx, account_id)` and no result. The Instagram section of `docs/08-modules.md` (a section the guide points at) says `NetworkCapabilities.public_posts`, `reply_window`, and `approved_templates`, and that `unknown` refuses a free-form send.

Expected: how a network module sets the account reply window.

What I did: `capabilities` raises `NotWired`. The check accepted that. Bluesky's public posts have no documented reply window. The chat window is unverified (item 8). I did not set `reply_window`. If the product default is `unknown`, a free-form send stays refused somewhere I was not allowed to read.

## 6. A stated maximum, and two image numbers

The settings section says: when the platform states no maximum, do not declare a setting and do not invent a number. The sample is 500, and the profile uses 200, which is under it. The refuse rule says a number past the maximum is refused.

Expected: whether "past" allows an equal value, and which image number is current.

What I did: no character setting. The post pages do not state a grapheme maximum. Image prose on the posts page says 1000000 bytes. The code on that page says 2000000. The creating-a-post page says 2 megabytes. The maximum in `settings.py` is 1000000. The profile sets every maximum to the stated ceiling, not above it. The check validated the profile, so an equal value is accepted. That was not clear before the run.

Write points, the 3000 requests per 5 minutes, the session limits, 4 images, 5 thread-gate rules, and the 52428800 blob ceiling are settings because the pages state them and this module's actions can hit them. Relay limits, labeler limits, and account-admin limits are in `TERMS.md` only. This module does not operate a relay, a labeler, or account creation.

## 7. The copied private-kind uuid

The migrations section says do not reuse `00000000-0000-7000-8000-00000000f101` or a uuid another module already inserts. It does not list the others. The starter inserts that uuid, and `new_module.py` copies the insert.

Expected: an allocated uuid, or a list.

What I did: `7f3c1a2e-9b64-7c11-8a20-4e6d8b0c1f22` for `bluesky.direct_message` only. Public mentions, replies, and quotes are not inserted. The migration applied, so this uuid did not collide with a row the check loads. I did not search other modules for their uuids.

## 8. Direct messages are named and not specified

`https://bsky.network/docs/api-directory/` says `chat.bsky.*` is the chat and DM API at `https://api.bsky.chat`. The sitemap that was fetched has no chat page. No rate limit, reply window, opt-in rule, or webhook for chat was on the pages that were opened.

Expected: the interaction id and the send id if the API has them, and the rules for a send.

What I did: `bluesky.direct_message` is a private interaction kind. `bluesky.send_private` is the action and is not public. The spam floor treats an automated message as spam. The consent floor refuses a private send without `consent`, and refuses it when `opted_out` is set. No chat client was written.

The X section of `docs/08-modules.md` says the shared opt-out words apply to every network that has private messages, under `conversations.floor.private_opt_out`. This module's prefix is `bluesky.`. Declaring that id would sit outside the prefix. I did not redeclare it. I also did not copy X's "engaged first" or "one reply" floors. The guide says that list is not for another network. Bluesky's pages do not state those two rules.

## 9. OAuth stops at the page that points elsewhere

`https://bsky.network/docs/oauth-client/` says to use an SDK and points at atproto.com for the specification. This pass could open `docs.bsky.app` and `bsky.social` only. `bsky.network` was the redirect target.

Expected: the connect parameters, scopes, and where the token is stored, from the guide plus that page.

What I did: `start_connect` and `finish_connect` raise `NotWired`. App-password sign-in is `bluesky.held.app_password`. The account password is refused by a floor. Nothing in settings is a secret. The DPoP, PKCE, and scope details are unverified.

## 10. Training is not on the pages

The guide says not to copy another network's floors, and that a recommendation is not a floor unless the stricter reading is chosen and written in the notes. No opened Bluesky page says "do not train." The absence is not a recommendation either.

Expected: no floor, or a floor marked as a stricter reading.

What I did: `bluesky.floor.no_training`, with that sentence in the notes.

## 11. A monitored email does not fit a numeric setting

The developer guidelines require a public email that is monitored, plus report and block paths. `settings.py` in the starter is an integer maximum. The guide does not show a string setting.

Expected: where the contact is stored.

What I did: no email in the repo and no string setting. `proposal_verdicts` refuses a content action unless `report_path` is true. The port does not call that function (item 1). The obligation is recorded on `bluesky.floor.reports`.

## 12. Mute points, delete, and lists

The rate-limits page counts repository writes. The following page says a mute is stored in the Bluesky App, not the PDS. It does not say whether a mute spends write points.

Expected: the point cost of a mute.

What I did: a mute defaults to 0 write points. Unverified.

The guide does not say whether `delete` is a public action. Deleting a public record is visible, so `bluesky.delete` is in `PUBLIC_ACTIONS`. Unlike and unfollow are that same delete, not new port methods.

`https://bsky.network/docs/bluesky-api/user-lists` is in the sitemap and was not read. List actions are not declared. Bookmarks are mentioned in passing on the following page and are not declared.

## 13. Which request `fetch_new` would make

Viewing feeds is documented as HTTP. `listNotifications` did not appear on the pages that were opened. Mentions, replies, and quotes are documented as record shapes, not as a delivery call.

Expected: the poll endpoint for one account.

What I did: `fetch_new` raises `NotWired`. Intake is recorded as polling. The endpoint is unverified.

## 14. Recommendations I did not promote

The posts page strongly recommends stripping image metadata and says the server may later refuse it. The visibility page recommends that other apps honour `!no-unauthenticated` for logged-out rendering. The guide says a recommendation is not a floor unless the stricter reading is chosen and the notes say so.

What I did: neither is a floor. `TERMS.md` says so. A wired upload would strip metadata. This module does not render a logged-out page.

## 15. The handler that stores nothing still raises

The migrations section says `on_network_deletion` stores nothing. The starter calls `not_wired`. The check proved the SQL, including a kind-only update.

What I did: the Python handler still raises `NotWired` for `bluesky.deletion`. The trigger clears `body` and does not write it back when `lifted_at` is set. I do not know whether the check called the Python handler.

## 16. `OutboundRequest` was used as the starter uses it

The guide lists the fields and then points at `src/kazsocial/modules/security/ports.py`. This task forbids `src/`.

What I did: kept the starter's `post_json`. The only URL is `https://127.0.0.1/bluesky`. `publish` calls `outward_action` before that, then raises `NotWired`. No Bluesky host is called. I do not know whether the real constructor has another required field. The import of `OutboundRequest` succeeds with `method`, `url`, `body`, and `timeout_s`.

## 17. Profile contents beyond the sample

The sample turns on the network id and publish. It does not say whether every other public action belongs in `options_on`.

What I did: every option that is not a floor and not held, except the table option, is in `options_on`. The check accepted the file. The notice `source` is the developer-guidelines URL, not `docs/08-modules.md`. The check did not reject that.

## 18. Install path

The guide's pip command needs `python -m pip`. This environment has no `pip` module. The guide's uv fallback was used:

```text
uv pip install -e examples/bluesky --python .venv\Scripts\python.exe
```

KazSocial was already installed from this checkout. I did not install it again.

## Files outside `examples/bluesky` that were read

Read because the guide says to, or because the guide links them and this task allows those links:

- `docs/10-developer-guide.md` — the whole guide.
- `docs/10-developer-guide.ar.md`, the verdict paragraph (about lines 410–459) — to see whether the Arabic copy names the verdict type. It does not.
- `docs/08-modules.md`, "X's rules as floors" and "Instagram, WhatsApp and Messenger as floors" (about lines 672–810) — the worked examples the guide names. The opt-out sentence in the X section is why item 8 does not redeclare that id.
- `scripts/new_module.py` — the copy command.
- `templates/network/` — the starter the command copies: `pyproject.toml`, `tests/test_module.py`, and the package files under `kazsocial_place_network/`.

Not read, on purpose: `src/`, `tests/`, `AGENTS.md`, `docs/04-decisions.md`, `docs/06-architecture.md`, `docs/07-conventions.md`, `docs/09-progress.md`, the previous `examples/bluesky` tree, and `examples/bluesky-run1-STUCK.md`. The guide links `src/` for `NetworkPort`, `OutboundRequest`, `Permit`, and the testing module. Those links could not be followed under this task. The check output was the substitute for the testing module.
