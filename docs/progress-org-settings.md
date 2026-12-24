# Organisation settings reach the code that obeys them

Date: 2026-12-22. Branch: `org-settings`, from `5cbd22d`.

## The problem

A profile stored an organisation's value, but no supported call gave it to an
adapter. A stricter limit was stored and not applied, and both guides said the
value reached the adapter through its config mapping.

## What was built

- `SettingReader` in [src/kazsocial/modules/profiles/ports.py](../src/kazsocial/modules/profiles/ports.py):
  `async def value(self, ctx: Context, setting_id: str) -> SettingValue`, and
  `SettingRefused` (a `RefusedBeforeEffect`). Option `profiles.settings.read`.
- `OrganisationSettings` in
  [src/kazsocial/modules/profiles/adapters/settings.py](../src/kazsocial/modules/profiles/adapters/settings.py).
  No cache. It reads through `kazsocial_tenant_settings_json` under the
  organisation's row security. No migration.
- `build_registry` puts a reader scoped to each adapter's module in
  `config["settings"]` when it has a database.
- Declarations may carry `default` and `shared`.
  `conversations.private_text.max_days` is shared, with default 30.
- The network starter declares `place.reply.max_chars` and enforces it.
- Both guides and [docs/07-conventions.md](07-conventions.md) describe it.
- Tests: `tests/test_organisation_settings.py`, real Postgres.

## Choices, each the stricter one

- A stored value outside its bounds or type is refused. It is not clamped.
- A setting with no declared default answers None.
- A module reads its own settings. It reads another's only when that one says
  `shared=True` and the reader's module requires its owner.
- An adapter with no reader in its config refuses. It does not use the
  platform's maximum.
- With a database, `build_registry` replaces a `settings` key the caller gave.
- `NetworkPort.check` may await the reader. It is still marked pure, and that
  one read is now written in the conventions.

## Every declared setting

Read at run time:

| Setting | Where |
|---|---|
| `conversations.private_text.max_days` | the conversations migrations' SQL functions |
| `governor.circuit.default` | governor, `services/decide.py` |
| `governor.public_approval` | governor, `services/decide.py` and its triggers |
| `place.reply.max_chars` | the network starter's `reply` (new) |
| `slack.message.max_chars` | Slack `send_card` (new) |
| `discord.message.max_length` | Discord `send_card` (new) |
| `discord.custom_id.max_length` | Discord `send_card` (new) |
| `discord.button.label.max_length` | Discord `send_card` (new) |
| `mastodon.account.bot` | Mastodon floors (new; it read `ctx.settings`, which does not exist) |
| `mastodon.server.rules_ack` | Mastodon floors (new, the same) |
| `mastodon.rate.max_per_5_min` | Mastodon requests (new, the same) |

Not read, and why:

| Setting | Why |
|---|---|
| `slack.link.code_minutes` | The connection store issues every code with the constant `CODE_TTL` (15 minutes). That file was not mine to change. **A lower value has no effect.** |
| `runtime.worker.idle_s`, `runtime.worker.units` | One worker serves every organisation. They come from `RuntimeNeeds`, not from an organisation. |
| `runtime.worker.maintenance_s` | The same. A per-organisation interval would change `runtime/services/worker.py`, which was not mine to change. |
| `storage.pool.*` (five) | The process's pool, read from the storage adapter's config. |
| `privacy.residency.region` | The residency service is not wired. |
| `tenancy.contact.email`, `mastodon.contact.email`, `place.contact.email` | Required or stored at install. Nothing sends them. |
| `bluesky.write.points_per_hour`, `bluesky.write.points_per_day`, `bluesky.api.requests_per_5_min`, `bluesky.session.per_5_min`, `bluesky.session.per_day` | The adapter keeps no counter. The floor judges numbers the runtime's proposal does not carry, so neither the platform's maximum nor a lower one is counted. |
| `bluesky.image.max_bytes`, `bluesky.post.max_images`, `bluesky.blob.max_bytes`, `bluesky.thread_gate.max_rules` | The adapter sends text only. No image, blob or thread gate is sent. |

## Contract changes

- `config["settings"]` is a reserved key of an adapter's config.
- Slack and Discord `send_card`, and Mastodon's sends, refuse without a reader.
- Mastodon `checks.stored_setting`, `floor_rows` and `floors_allow` take the
  values the adapter read, not `ctx`.

## The module check

`python -m kazsocial.testing` calls a wired method with no database, so it has no
settings reader, and a method that refuses without one fails the check. The
adapter supplies a stand-in through `for_check`, as Slack's does. Both guides
say so.

## Tests changed

- `examples/slack/tests/test_module.py` and
  `examples/discord/tests/test_module.py`: the tests that send a card give the
  adapter a reader and a context with an organisation.
- `examples/mastodon/tests/test_module.py`: the adapter is given a reader, and
  the recorded rules text is now `read_18_December_2026`. The old text has
  spaces, which the database refuses for that setting.

## Debts

- No supported call changes one setting after a profile is applied:
  `PostgresSettingsStore` is a stub, and `add_module` refuses a changed value.
- There is no free-text value type. A typed acknowledgement is a token.
- Workspace settings are not read by this port.
- The Mastodon request counter is in memory, per process.
- The connection store should use `slack.link.code_minutes`, never longer than
  `CODE_TTL`.
- `python -m kazsocial.testing mastodon.network` reports `mastodon.send_private
  has no binding`, before and after this work.
