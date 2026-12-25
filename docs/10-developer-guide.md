# Building a module

This guide is for a developer who has KazSocial installed and wants to add a
platform without editing KazSocial. The platform can be a public network or a
staff channel. The package is yours. KazSocial loads it through the entry-point
group `kazsocial.modules`.

The starters are [templates/network](../templates/network) and
[templates/channel](../templates/channel). Copy one with
[scripts/new_module.py](../scripts/new_module.py). Do not edit the starters
in this repository. Edit the copy.

## 1. What KazSocial is

KazSocial is a framework. An organisation runs an agent that reads and answers
on networks, and that staff control from chat apps. The organisation is the
boundary of every row. English and Arabic are equals.

The layers, from the bottom:

1. The kernel: manifests, the loader, registries, `Permit`, and the gates.
   See [docs/06-architecture.md](06-architecture.md).
2. Modules the product ships: storage, security, conversations, the
   governor, flows, and the networks that are already here.
3. Your module, installed beside those, never inside them.

A module may import the kernel, its own package, and the `ports` of a
module it names in `requires`. It may not import another module's adapter,
service, or options. It may not import a third-party package except inside
an adapter method, and only when that package is that module's SDK. An SDK has
one owner: when two modules list it in `sdk_homes`, the check tells both and
KazSocial does not start (`sdk_has_two_owners`). The
core is not edited because a new platform is data: ids, titles, tables, and
one adapter. The registries are filled from the installed modules. There
is no central list to patch.

## 2. Before you write code

Read the platform's current developer terms. Record each rule with the page
and the date you read it. Decide which rules are floors.

A **floor** is a rule no profile, setting, or organisation can turn off.
A **held** id stays off until you record a decision. A profile that turns
it on is refused. It may be listed in `options_off`. A **capability** is one option: a stable id, an English
title, an Arabic title, and an anchor. A **public action** is an action
the audience can see. The governor treats it as public. A private reply is
not a public action.

Worked examples, recorded in [docs/08-modules.md](08-modules.md):

- X, under "X's rules as floors". Reply only after the person engaged,
  one reply per interaction, no uninvited mention, a DM only after the
  person wrote, no training on the platform's content.
- Instagram, WhatsApp, and Messenger, under "Instagram, WhatsApp and
  Messenger as floors". A reply window, an approved template where the
  network requires one, and a path to a person.

A profile file is one for every organisation. Where an organisation may run
its own server with its own terms, record the software's terms in the profile,
and ask that organisation for a tenant setting saying it read its server's
rules, which a floor refuses without ([examples/mastodon](../examples/mastodon)
does this).

**How the platform proves a webhook.** Check this before you start. The core
verifies a signature over the body, with a time, a message id and the public
address where the platform signs them (HMAC, Ed25519, RSA and ECDSA P-256), a
shared token, and a signed token (JWT) checked against the platform's key set
(see "Signatures"). It answers a challenge in the query, or in a JSON body that
a field or a request header marks. It cannot verify a key fetched from a
certificate address named in the request, or a signature over re-ordered form
fields, and it cannot answer a body challenge whose answer you must compute (a
signed echo) or that differs by account. A platform that needs one of these
needs a change to KazSocial. A signature carried inside the body can be
verified (see "A signature inside the body").

Your module records its own floors the same way, in `kinds.py`, with the
page and the date in the notes. A staff channel declares no network id, no
interaction kind and no floor (section 5).

## 3. Start from the template

From a checkout of KazSocial:

```text
python scripts/new_module.py network river --title-ar نهر --into river
python scripts/new_module.py channel river --title-ar نهر --into river-channel
```

`--into` must not exist yet: the command refuses a folder that is there.
Keep your notes, such as your reading of the platform's terms, outside it
until you have copied.

The command also refuses a name or a prefix that another module owns: one
KazSocial ships, one installed here, or one under `examples/`. It says which.
Choose another name or `--prefix`, or use that module. For example KazSocial
ships `networks.whatsapp`, which owns `whatsapp.`. List what is taken:

```text
python scripts/new_module.py --taken
```

`river` is the platform name. `--title-ar` is required. The command
refuses a title that has no Arabic letter. Every id in `NETWORKS` ends in
`.network`: the profile rules tell a network by that ending, so the check and
startup refuse another spelling. A network's prefix defaults to
`river.`. A channel copy's prefix defaults to `riverch.`, so the two do not
overlap. The module id is the prefix and the kind (`riverch.channel`), and
its tables start with the prefix too (`riverch_chats`); `--prefix` changes
both. Every id you register must start with your prefix. The command
copies the starter and replaces every sample name where it is a whole
token: `PlacePort`, every class name that holds `Place` (such as
`SimulatedPlaceNetwork`), `place_`, `place.`, and the bare word `place` in a
host or a path. A longer word that only contains it, such as `replace_all`,
stays.

KazSocial is not published on a package index. Install this checkout into a
virtual environment, from the repository root. The environment may be one
that uv made. Use that same tool for KazSocial and for your package.

With uv:

```text
uv venv
uv pip install -e .
uv pip install -e river
```

When the environment has no `pip` module, point uv at its Python:

```text
uv pip install -e . --python .venv\Scripts\python.exe
uv pip install -e river --python .venv\Scripts\python.exe
```

With pip:

```text
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\python.exe -m pip install -e river
```

Where a virtual environment keeps its programs in `bin`, the pip command
is `.venv/bin/python -m pip install -e .` and then the same python with
`-m pip install -e river`.

An editable install writes `<package>.egg-info/`. The starter's
`.gitignore` contains `*.egg-info/`, so that directory is not part of the
module. Keep that line.

Python 3.12 or newer. The package version in this repository's
`pyproject.toml` is `0.0.0`. The kernel version is `0.1.0`. A module's
`kernel` field is that kernel range, not the package version. pytest is
the `test` extra: `.venv\Scripts\python.exe -m pip install -e ".[test]"`.

Install your package from its local path. The same interpreter runs the
check:

```text
.venv\Scripts\python.exe -m pip install --no-deps river
.venv\Scripts\python.exe -m kazsocial.testing river.network
.venv\Scripts\python.exe -m pip install --no-deps river-channel
.venv\Scripts\python.exe -m kazsocial.testing riverch.channel
```

A channel copy uses its own prefix. For the sample command that writes
`river-channel`, the id is `riverch.channel` and the install path is
`river-channel`.

Name migrations `migrations/0001_name.sql`, then `0002_name.sql`, in
order. Do not change a file that has already been applied. Add the next
file. `python -m kazsocial.testing` applies those files on a new Postgres
that listens on 127.0.0.1. A process start runs the same migration order
after the package is installed.

`PROFILES` in `profiles.py` registers the profile. The file is
`profiles/<id>.toml`. Apply it with `apply_profile` for one organisation.
A second profile is refused. Reset replaces every module and option choice.
Use reset only to start over.

Add a platform with `add_module`. The organisation must already have a
profile. The call turns on the module, the options its profile names, or
the options you pass, and the settings that are not set yet. Pass the
profile that module ships, or omit it when the module ships one. Another
module's profile is refused. A parent input stays required when the child
extends it, including when you pass the options yourself. Pass `query`.
The service calls it with `select kazsocial_tenant_settings_json(<organisation id>)::text`.
Return that text. The service reads the organisation's settings from it. Do
not pass a map of settings. A key that is already set stays, including
`governor.circuit.default` and `governor.public_approval`. Those two cover
the new network when they are already set. The call does not turn off or
change a choice the organisation already made. An option the profile lists
in `options_off`, when the organisation has no row for it yet, is stored
off with origin `organisation`. A later addition does not turn it on. Do
not write one combined profile.

The add is refused, and nothing is written, when it would change a setting
the organisation already set, turn on a held option, loosen a floor, leave
a required input unset, or name a module that is not installed. The message
is English and Arabic and says what to do. The same call again, with the
same options and the same settings, writes nothing and does not raise,
even when the profile names an option the organisation turned off. That
option stays off, and the returned options do not list it. The service
reads `kazsocial_tenant_option_choices_json` for that. The database reads
`kazsocial_tenant_settings_json` again and refuses a different value. It also
refuses a missing dependency, a required input that was left out, and an
option that belongs to another module.

`remove_module` turns that module off and turns off the options that were
on. It does not delete the organisation's rows. `kept_floors` stays true,
so the network's floors keep applying to the rows that remain. An option
the organisation had turned off stays off: its `off_cause` is
`organisation`. An option this call turns off is `removal`, and
`removed_with` names the module. A later `add_module` turns the module back
on and turns those options back on. It does not turn on an option the
organisation itself turned off, including an option turned off while the
module was already absent. An option turned off before that origin was
recorded, on a module that was removed, is `off_cause` `unresolved`.
The upgrade leaves it off. `add_module` does not turn it on, and the
returned value names it. Turning that one option on is a deliberate choice. Turning the module off in that same way keeps
it off until reset. A module the organisation turned off
(`kept_floors` false) does not come back until reset. A module that another
enabled module requires stays on.

Run the package's own tests with the environment's pytest. The
repository's pytest discovery reads `tests` at the KazSocial root, so run
from the root and pass the package path (from inside the package, pass
`.` instead):

```text
.venv\Scripts\python.exe -m pytest river
.venv\Scripts\python.exe -m pytest river-channel
```

Publish a wheel from that directory and install the wheel, not the
checkout, into a clean environment. `--no-build-isolation` uses the build
backend already installed, so install it first: `setuptools>=68`, the one
the starter declares. Build the channel too; its distribution and id differ.

```text
.venv\Scripts\python.exe -m pip install "setuptools>=68"
.venv\Scripts\python.exe -m pip wheel --no-deps --no-build-isolation -w dist river
.venv\Scripts\python.exe -m pip wheel --no-deps --no-build-isolation -w dist river-channel
python -m venv .clean
.clean\Scripts\python.exe -m pip install -e .
.clean\Scripts\python.exe -m pip install --no-deps dist\kazsocial_river_network-0.1.0-py3-none-any.whl
.clean\Scripts\python.exe -m pip install --no-deps dist\kazsocial_river_channel-0.1.0-py3-none-any.whl
.clean\Scripts\python.exe -m kazsocial.testing river.network
.clean\Scripts\python.exe -m kazsocial.testing riverch.channel
```

The wheel must contain `module.toml`, the SQL files and the profile
files. Then run `python -m kazsocial.testing river.network` again.

The entry point name is the module id. For the network starter that id is
`river.network`. It must match `id` in `module.toml`.

**What the network starter carries that is only a sample.** Each line is one
thing to delete together with what belongs to it. Run your tests and the check
after each:

- `simulator.py` with its tests, `test_simulator.py`: nothing else imports the
  simulator. The channel starter has the same pair;
- `http_call.py`: nothing imports it, delete it by itself;
- `checks.py`: the adapter imports `empty_secret_refused` and `outward_action`.
  Keep those two, or take them out of the adapter too. The `demo_` functions
  are the guide's examples and may go. No test imports the file;
- the profile's notices: they cite `example.com` and a made-up date, and say
  `terms_read = false`. Write the platform's page and the day you read it;
- `ports.py` (`PlacePort`), `read_note`, `migrations/0001_notes.sql` and the
  option `place.table.notes`: a stored table of your own. A module that stores
  no content needs none of them;
- `place.private_note` and its option: only for a network with private
  messages. A public-only network removes it here and in its migration;
- `fixtures.py`: the values the check uses, yours to rewrite.

`test_module.py` tests the adapter and the profile and imports none of
the samples above.

### Ids, the manifest, and kinds

The manifest is `module.toml`. `layer` for a network or a staff channel is
6. Require the modules whose ports you import, and `storage` when a migration
references `tenants`; `requires` is that list. A network starter
requires `storage`, `conversations`, and `security`. A channel starter
requires `storage`, `channels`, and `security`.

`kinds.py` holds the tuples the registries read. This block is the sample.
It runs:

```python runnable
def demo_kinds() -> None:
    """A network id is a dotted id under the module prefix."""
    from kazsocial.kernel.i18n import Bilingual as B
    from kazsocial.kernel.registry import Declaration

    networks = (Declaration("place.network", B("Place", "مكان")),)
    floors = (
        Declaration(
            "place.floor.one_rule",
            B("One rule", "قاعدة واحدة"),
            "A stated rule of this network.",
        ),
    )
    assert networks[0].id == "place.network"
    assert floors[0].id.startswith("place.")


if __name__ == "guide_example":
    demo_kinds()
```

The file also declares `INTERACTION_KINDS`, `ACTION_KINDS`,
`PUBLIC_ACTIONS`, and `HELD`. One id may sit in more than one of these
registries, and in `OPTIONS`. It must not be declared twice in the same
registry. A public action id is also an action kind. A held id may also
be an option. Do not list a held id under `options_on`. An interaction
kind is not an action kind: what arrived is not the action that sends.
The check refuses a public action that is not an action kind, and an id
that is both an interaction kind and an action kind.

`PRIVATE_ACTIONS` is the same shape as `PUBLIC_ACTIONS`, for an action that
goes to one person. Every action has exactly one visibility: an action that a
flow may name (in `FLOW_ACTIONS` and `ACTION_KINDS`) is in `PUBLIC_ACTIONS` or
in `PRIVATE_ACTIONS`, never both, and the check refuses it otherwise. An
action with no visibility is refused when a send is asked for.
`conversations.send_private` is already declared private: a module that binds
it in `ACTION_METHODS` declares nothing more. Its own private action, such as
`place.whisper`, goes in `ACTION_KINDS`, `PRIVATE_ACTIONS` and
`ACTION_METHODS`.

### Options, settings, and ports

`options.py` is one `Option` per capability. The title is a `Bilingual`.
The anchor is `py:<module>:<Class>`, `py:<module>:<name>`, or
`table:<name>`. The class anchor must be the class's real module path.

`settings.py` declares a maximum the profile cannot raise. The sample
setting is `place.contact.email`: no maximum, because the platform states
none, and `value_type` `email`. When the platform states no maximum, do not
declare a setting for it. Do not invent a number. A profile cannot raise a
maximum you did not declare, and it must not be given one you made up.

A secret is a vault reference, never a setting. Plain text the organisation
types, such as a monitored contact address, is a tenant setting. Declare
it in `settings.py` with no maximum and no minimum. Put its id in the
profile's `inputs`. Install refuses until the organisation supplies it. A
floor requires that text by returning `allowed` false when the stored
value is empty. A missing read is the same refusal.

`ports.py` holds records and any port that is yours alone. Publish, reply,
send_private, and delete stay on `NetworkPort`. Like, follow, and any
other outward action are not new methods on that port. Declare the id in
`ACTION_KINDS`. Declare it in `PUBLIC_ACTIONS` when the audience can see
it, and in `HELD` when it must stay off. Perform it the same way as
publish: KazSocial issues the permit and journals the call, and your action
uses `HttpClientPort`. Declaring the id does not add a method. The runtime
dispatches it only when its action map names a port method.

```python runnable
def demo_like() -> None:
    """Like is an action id. It is not a new method on NetworkPort."""
    from kazsocial.kernel.i18n import Bilingual as B
    from kazsocial.kernel.registry import Declaration

    like = Declaration("place.like", B("Like", "إعجاب"))
    assert like.id != "place.publish"
    assert "." in like.id


if __name__ == "guide_example":
    demo_like()
```

`NetworkPort` methods, with their parameter names:

```text
capabilities(ctx, account_id)
floors(ctx)
check(ctx, proposed)
start_connect(ctx, workspace_id, redirect_uri)
finish_connect(ctx, state, code)
connect_with_keys(ctx, workspace_id, keys)
renew_token(ctx, account_id, token)
disconnect(ctx, account_id)
verify_webhook(headers, body)
accept_challenge(query)
receive(headers, body)
fetch_new(ctx, account_id, cursor)
conversation(ctx, account_id, external_id)
publish(ctx, permit, account_id, content)
reply(ctx, permit, account_id, in_reply_to_external_id, content)
send_private(ctx, permit, account_id, conversation_external_id, content)
delete(ctx, permit, account_id, external_id)
reconcile(ctx, account_id, effect_id)
lookup_person(ctx, account_id, external_user_id)
deletions(ctx, account_id, since)
```

Their types are in the method block of section 5. `ReceivedInteraction` is
what intake returns, `OutgoingContent` is what a send is given, and
`ConnectedAccount` is what you save:

`ReceivedInteraction`

<!-- contract:received -->
| Field | Type | Default |
|---|---|---|
| `network` | `NetworkId` | `-` |
| `external_account_id` | `str` | `-` |
| `kind` | `str` | `-` |
| `external_id` | `str` | `-` |
| `external_user_id` | `str` | `-` |
| `occurred_at` | `datetime` | `-` |
| `visibility` | `Visibility` | `-` |
| `text` | `str` | `''` |
| `handle` | `str` | `''` |
| `display_name` | `str` | `''` |
| `language` | `str \| None` | `None` |
| `conversation_external_id` | `str \| None` | `None` |
| `in_reply_to_external_id` | `str \| None` | `None` |
| `reply_window_ends_at` | `datetime \| None` | `None` |
| `reply_token` | `str` | `''` |
| `reply_token_expires_at` | `datetime \| None` | `None` |
| `edited_at` | `datetime \| None` | `None` |
| `edit_external_id` | `str \| None` | `None` |
| `unreadable` | `bool` | `False` |
| `has_attachment` | `bool` | `False` |
| `withdrawals_only` | `bool` | `False` |
| `automated` | `bool` | `False` |
<!-- /contract:received -->

`OutgoingContent`

<!-- contract:outgoing -->
| Field | Type | Default |
|---|---|---|
| `text` | `str` | `-` |
| `language` | `str` | `-` |
| `media` | `tuple[UUID, ...]` | `()` |
| `template_id` | `MessageTemplateId \| None` | `None` |
| `extras` | `Mapping[str, Any]` | `dict()` |
| `reply_token` | `ReplyToken` | `ReplyToken()` |
<!-- /contract:outgoing -->

`ConnectedAccount`

<!-- contract:account -->
| Field | Type | Default |
|---|---|---|
| `id` | `ConnectedAccountId` | `-` |
| `workspace_id` | `WorkspaceId` | `-` |
| `network` | `NetworkId` | `-` |
| `external_id` | `str` | `-` |
| `handle` | `str` | `-` |
| `status` | `AccountStatus` | `-` |
| `connected_at` | `datetime` | `-` |
| `display_name` | `str` | `''` |
| `reply_window` | `ReplyWindow` | `ReplyWindow.UNKNOWN` |
| `webhook_secret_ref` | `UUID \| None` | `None` |
| `webhook_challenge_ref` | `UUID \| None` | `None` |
| `address_shared` | `bool` | `False` |
| `first_connection_id` | `ConnectedAccountId \| None` | `None` |
| `closed` | `bool` | `False` |
<!-- /contract:account -->

`OutboundRequest` fields: method, url, headers, body, timeout_s, max_bytes,
allow_http, allow_private, local_only, follow_checked_redirects,
client_certificate, delivers_nothing. `headers`, `body`, and the fields after `body` have
defaults. `body` defaults to `None`. The
class is in
[src/kazsocial/modules/security/ports.py](../src/kazsocial/modules/security/ports.py).
`NetworkPort` is in
[src/kazsocial/modules/conversations/ports.py](../src/kazsocial/modules/conversations/ports.py).

`timeout_s` is one deadline for the whole exchange, redirects and body
included. A redirect to another origin keeps no credential, cookie or custom
header, and a 307 or 308 that carries a body to another origin is refused.
The log shows no query and no user info.

A table of yours that keeps a person's words, or text made from them, clears
it on deletion, expiry and opt-out. A network deletion is
`conv_network_deletions`. The other causes set
`conv_interactions.source_erased_at` and `conv_drafts.source_erased_at`:
use a trigger on `update of` that column.
While a legal hold is in force, removing a person or interaction row is
refused. After a release, the next expiry run updates
`derived_swept_releases`: clear again on that column too.

`FloorVerdict` fields: floor_id, allowed, reason, needs_person, check.

`ProposedAction` fields: action, account_id, interaction_id, person_id, text, draft_id, draft_version, subject_id.

`NetworkCapabilities` fields: network, public_replies, private_messages,
edits, deletes, polls, quotes, public_posts, reply_window,
approved_templates, max_text_length, media_kinds, extras.

`text_length(ctx, text)` is how long a text is, in the same units as
`max_text_length`. The port's own method counts UTF-16 code units, which is
how the approval desk counts when a platform sets nothing. Compare a draft
with `max_text_length` only through `text_length`. A platform whose count is
different, such as X's weighted length, overrides the method and sets
`max_text_length` in those units.

`reply_window` on `NetworkCapabilities` has three values. `True`: the
platform has a reply window. `False`: the platform's own page states there is
none. `None`, the default: not stated. Only an explicit `False` means none;
with `None` or `True`, an account whose window is `unknown` may not send
free-form. The account's own window is separate: set
`ConnectedAccount.reply_window` in `finish_connect`; its default is `unknown`.
`unknown` refuses a free-form send. `none` means no window applies to the account.
`timed` means a null end is a closed window.

`reconcile` returns `EffectResult` once it is wired. Fields: outcome,
effect_id, external_id, detail. `outcome` is `done`, `refused`, or
`unknown`. Until the call exists, the method raises `NotWired`, like every
other method that would call the platform.

The worker calls `reconcile` for every send that has no answer: after a
send raised, or 60 seconds after a worker died while sending. It asks up to
eight times, waiting longer each time (30 seconds, doubling to an hour),
with a 30 second limit for each call and no database transaction open. So
`reconcile` only reads: it never sends. Answer `refused` only when the
platform shows that the send did not happen, and `unknown` when you cannot
tell. After the last call the run is `unknown`, staff are told through the
event `flows.run_unknown`, and nothing is sent again.

**Never send it again yourself,** also when the platform's idempotency key
makes a repeat safe: not later, and not a second time inside the same call. A
second request leaves without the stop switch, the approval and the person's
opt-out being asked again, and the safety of the key is the platform's promise,
not something KazSocial can check. Return `UNKNOWN`, and let `reconcile` find
out.

`reconcile` is given no conversation. Declare
`runtime_needs = {"journal": ("get",)}` and call
`await self.config["journal"].get(ctx, effect_id)`: it returns the record below,
or `None`. `target` is the account's id, and no field names the conversation. If
the platform can only be asked per conversation, write it down before you send:
a table of your own with `id uuid` (the `effect_id`) and `external_id text`
(the conversation's id). The deletion proof reads both as ids.

<!-- contract:journal-record -->
| Field | Type | Default |
|---|---|---|
| `id` | `EffectId` | `-` |
| `kind` | `str` | `-` |
| `target` | `str` | `-` |
| `status` | `EffectStatus` | `-` |
| `idempotency_key` | `str` | `-` |
| `attempt` | `int` | `-` |
| `created_at` | `datetime` | `-` |
| `finished_at` | `datetime \| None` | `None` |
| `external_id` | `str \| None` | `None` |
| `detail` | `str` | `''` |
| `started_at` | `datetime \| None` | `None` |
<!-- /contract:journal-record -->

The first line of a record's docstring names the table in two backtick
characters on each side, as in a Markdown code span. Every field is a column.

### The adapter, the secret, and HTTP

The adapter subclasses `Adapter` and the port. It builds with no required
arguments. A method that would call the platform raises `NotWired` for its
`option_id`, including when the check calls it with realistic
arguments.
`floors`, `check`, and `capabilities` are pure decisions. They return
values. The check accepts those values and refuses a wrong shape. It still
refuses a platform method that returns instead of raising `NotWired`.

An empty webhook secret is refused. A missing header is not equal to an
empty secret:

```python runnable
def empty_secret_refused(secret: str) -> bool:
    """True when a webhook secret is empty or blank."""
    return not bool(secret and secret.strip())


def header_absent(headers: dict[str, str], name: str) -> bool:
    """True when the header is not in the request. An empty value is present."""
    return name not in headers


def demo_secret() -> None:
    """An empty secret is refused. A missing header is not an empty secret."""
    assert empty_secret_refused("") is True
    assert empty_secret_refused("   ") is True
    assert empty_secret_refused("s3cret") is False
    assert header_absent({}, "x-place-secret") is True
    assert header_absent({"x-place-secret": ""}, "x-place-secret") is False


if __name__ == "guide_example":
    demo_secret()
```

One path reads a secret. Parse `secret://<uuid>`, then call
`SecretStorePort.resolve(ctx, ref)`. That returns a `SecretValue`. Call
`reveal` on that value, and pass the string straight to the check that
needs it. Do not call `reveal` on the store. The approval desk uses this
path. A reference that is not `secret://<uuid>` changes nothing.

```python runnable
def demo_resolve() -> None:
    """Resolve a vault reference. The store method is resolve, not reveal."""
    from kazsocial.modules.security.ports import SecretRef, SecretValue, parse_secret_uri

    ref = parse_secret_uri("secret://00000000-0000-7000-8000-0000000000aa")
    assert isinstance(ref, SecretRef)
    assert ref.uri() == "secret://00000000-0000-7000-8000-0000000000aa"
    value = SecretValue("s3cret")
    assert value.reveal() == "s3cret"
    assert "s3cret" not in repr(value)


if __name__ == "guide_example":
    demo_resolve()
```

**Tenant routing before a webhook.** A webhook arrives before any
organisation is known. The router reads the key from the request (the hashed
path segment, the chat app's id) and calls `TenantRoutesPort.resolve(kind, key)`
on `PostgresTenantRoutes`. It then builds the `Context` from the organisation
that call names. An unknown key is refused, never guessed. `tenant_routes` has
forced row security: an organisation reads and changes only its own routes.
`resolve` is `@tenantless`: it runs through the port's tenantless transaction
and calls `kazsocial_route_tenant`, which answers one key with the id of its
active organisation and lists nothing. `add` refuses a key that already routes
to another organisation, without saying which. Only the organisation a key
routes to may remove it.


A missing header is not an empty secret. The network starter returns false
when its header is absent, and when the value is empty or blank. The
channel starter receives the secret as an argument and does not look for a
header. When the platform has no inbound webhook, say so. Leave
`verify_webhook` refusing an empty secret, and do not invent a header name
the platform does not use. When there is no handshake, `accept_challenge`
returns `None`.

A pure method answers; it never raises `NotWired`. Each answers the closed
value when the platform has nothing to say:

| Pure method | The closed answer |
|---|---|
| `verify_webhook` | `False` for a missing signature, a wrong signature, a stale timestamp, or a body that is not text. |
| `handshake`, `accept_challenge` | `None` when the request is not a challenge, or the platform has no handshake. |
| `parse_webhook`, `receive` | `()` when there is nothing to read, a body of an unexpected shape included. A field of the wrong type gives no message. |
| `floors`, `check` | One value for every declared floor id; an empty tuple only when `FLOORS` is empty. |
| `capabilities` | The `NetworkCapabilities` of this network. |

Every method that would call the platform raises `NotWired` until it is
wired, with the adapter's `option_id`.

A platform that calls no address of yours is polled (`fetch_new`), or delivers
over a connection you hold open (`stream`, below). Record the intake as
`INTAKE` in `kinds.py`, one of `polling`, `stream`, or `webhook`. The check
reads that name. `capabilities` repeats it in `extras` under `intake`. Do not
invent a chat API. A private message,
when the platform has one, is a private interaction kind and a separate
action id for sending it.

What the runtime does with each intake:

| `INTAKE` | What the runtime does |
|---|---|
| `polling` | `poll` calls `fetch_new` with the stored cursor. |
| `webhook` | `webhook` calls `verify_webhook`, then `receive`. |
| `stream` | The worker holds `open_stream` for each connected account. |

**Polling runs by itself.** `runtime.start()` calls `poll` for every connected
account of a polled network, in every organisation the worker serves. The wait
between two polls of an account is `RuntimeNeeds.poll_s`
(`runtime.poll.interval_s`, 60 seconds, never under 10). When your platform
needs longer, declare it on the adapter: `POLL_INTERVAL_S = 900`. The runtime
uses the longer of the two. It is a number of seconds from 0 to 86400: the
module check and the start refuse anything else. One account is never polled
twice at once, also by two workers, and its next time survives a restart. The
next time is stored before your platform is asked, so a worker that dies does
not have it asked again sooner. Database work your `fetch_new` does through
`config["database"]` shares the poller's limit of a third of the connection
pool; you write nothing for that. Keep no transaction open while you ask the
platform. Each poll has a deadline of
60 seconds: let `asyncio.CancelledError` through. A failure doubles the wait, to
an hour at most. Raise `RefusedBeforeEffect` with `not_before` when the platform
says when to come back; it is honoured up to 24 hours. A stream is not polled.

**A connection held open** (a gateway, socket mode). Set `INTAKE = "stream"` on
a network, or `STREAMS = True` on a staff channel's class, and write
`open_stream`; a channel's takes the connection where this takes `account_id`,
and yields `IncomingMessage` items.

```text
async def open_stream(self, ctx, account_id, cursor):
    token = ...                    # your reference, from the vault
    socket = await self.config["http"].socket(ctx, OutboundRequest(method="GET", url=URL))
    try:
        await socket.send(hello(token, resume_from=cursor))
        while True:
            said = await socket.receive()      # None: the platform closed
            if said is None:
                return
            event = json.loads(said)
            yield StreamEvent(items=self.read(event), cursor=event["seq"])
            await socket.send(acknowledge(event))    # runs after it is stored
    finally:
        await socket.close()
```

`StreamEvent` is in `kazsocial.modules.conversations.ports`. The core stores the
items, with the cursor in the same write, before your generator goes on, so
acknowledge after the `yield`. A chat's message is acted on first and its cursor
saved next. The same message twice is one message, by its `external_id`. One
worker holds one connection under a claim it renews, never two. When it ends or
raises, the core connects again from the last cursor, waiting longer after each
quick failure, to five minutes at most. Yield an empty `StreamEvent` for each
heartbeat the platform answers: after `STREAM_IDLE_S` (120) seconds of silence
the connection is given up. Send your heartbeats from a task you end in the
`finally`. Raise `CredentialsRefused` to ask for a new sign-in. A closed or
withdrawn account, a module switched off, a suspended organisation and shutdown
close it within 15 seconds; the stop switch does not, as it does not stop
polling: receiving sends nothing anyone sees.

`socket` takes `wss://` (`ws://` needs `allow_http`), checks and pins the address
as a request does, follows no redirect and keeps the URL's secrets out of logs.
`timeout_s` bounds the opening and `max_bytes` one message; `socket.close_code`
is the platform's reason. There is no outbound proxy, as for requests. A
platform whose connection is not a WebSocket keeps its client in the module's
own adapter, with its `SDK_HOMES` line.

For the check, `fixtures.py` gives `STREAM = {"frames": [...], "external_ids":
[...]}`: made-up frames of one connection. It plays them, breaks the
connection, and connects again from your last cursor.

**What intake may write.** `fetch_new` sends a write to the platform only when
the account can receive nothing without it and no person can see it, such as
registering a subscription or acknowledging what was delivered. It never sends
anything a person sees, and nothing that changes who is in a conversation.
Accepting an invitation is seen by its members: do not do it from `fetch_new`. A
person accepts it in the platform's own app. The reason: KazSocial calls
`fetch_new` only for a connected account whose module and option are on, but the
stop switch does not hold polling, a write from intake passes neither the
journal nor the switch, and your module cannot read the switch. `receive` writes
nothing.

**What to return.** Only what is addressed to the account: what names it,
answers it or is written to it, plus deletions, blocks and requests to stop. In
a group chat or a channel, leave every other message out: what you return is
stored. Leave out what the account itself wrote; the core does not answer it,
and would keep it as a person's message. A draft is not given the post a comment
hangs under: there is no field for it, and the core does not call
`conversation`. The cursor is yours and may be any text, such as one position
for each of your posts as JSON.

**The first poll, and a cursor the platform refuses.** Everything you return is
stored, however old it is, and handed to the flows unless the platform dates it
before this organisation first connected the account. So on the first poll
(`cursor` is `None`) return everything since the account was connected, or take
the cursor when you connect and read from it. Never return only the cursor that
means "from now": what arrived between the connection and the first poll, a
request to stop included, would be lost. The cursor you return must not be
`None`, or the next poll is a first poll again (only a platform that itself
keeps your place, and hands each message out once, needs no cursor). The core
keeps what is older than the connection without work, so you need not filter it
out, and a withdrawal in it is still honoured.
A poll that
raises keeps the old cursor, so a cursor the platform refuses would fail for
ever: catch that one refusal and start again. Where the platform can list from a
time or a message id, read from the last one you had (a message already stored
is neither stored nor answered twice). Where it cannot, do as on a first poll:
what arrived in between is lost, so log a warning with no content.

**Intake, step by step.** `Host.poll` (or `Host.webhook`) is the one path
from a platform event to a flow run:

1. `fetch_new(ctx, account_id, cursor)` (polling), or `verify_webhook` then
   `receive(headers, body)` (webhook), returns `ReceivedInteraction` items.
2. Each item is checked: its network is the account's, its kind is an
   installed interaction kind, and its visibility is the port's own type. A
   batch that names another account or another network is refused, not half
   stored.
3. The person is observed with `observe_person`. Intake writes no tag,
   restriction or group. The one exception is an opt-out word in a private
   message (below).
4. The interaction and its thread are stored: one thread per account and
   external id.
5. `advance_intake` stores the interactions, a pending work row for each, and
   the new cursor in one transaction. A committed cursor never skips
   unfinished work: a model failure releases that row and the rest of the
   batch still runs.
6. Each pending row runs the first matching flow, in the store's priority
   order. The flow drafts, asks the governor, and dispatches the action
   through the effect journal.

**Closed is not the same as could not tell.** `Host.webhook` returns when the
batch is stored, or when it is refused for good: a signature that does not
verify, an account that is not connected, a module or an option that is off.
When it could not tell, for example a database fault while it read the
account, the profile or the cursor, or while it stored, it raises. The route
then answers with a retryable error (HTTP 503), never with success and never
with a permanent refusal, so the platform delivers the event again. A
`verify_webhook` or `receive` that cannot finish raises too; it does not
return `False` or `()` for a fault. `Host.poll` raises the same way and keeps
the cursor. A stored message whose account cannot be read keeps its text: the
claim goes back with an increasing wait.

**One item has a deadline.** The runtime gives one stored message, and one
pass of its completion work, 300 seconds. Past that it cancels the task and the
claim goes back with a retry. An adapter method lets
`asyncio.CancelledError` through and does not catch it to carry on. A send that
was cut off is not repeated: its effect stays `running` or `unknown` in the
journal, and `reconcile` is how its outcome is learned.

**One bad item does not stop an account.** The store removes NUL from every
received string. A handle, a name or a language that cannot be kept is
repaired. An item whose text is longer than 200,000 characters or has a lone
surrogate, whose identifier is longer than 1,024 bytes or has one, or whose
time is missing or unreadable, is recorded without its text, its work marked
`failed`, and the rest of the batch and the cursor go on. A batch that names
another account or network, an unregistered kind or a visibility that is not
the port's type is still refused whole. Its opt-out words, edits and deletions
of this account are honoured all the same. A webhook address
(`receive_webhook`) instead drops such an item, counts it in `reply.dropped`
and keeps the others.

The runtime builds the Host; your module does not. The adapter the runtime
uses is the one the registry returns for the account's network.

**Events.** A follow, a block or a deletion is not a message. Declare each such
kind on your network adapter: `EVENT_EFFECTS = {"yours.block":
EventEffect.BLOCKS}`, with `NOTHING`, `BLOCKS`, `UNBLOCKS`, `DELETES` or `DELIVERY_FAILED`, and
report it from `receive` or `fetch_new` as a `ReceivedInteraction` of that
kind. An event is stored as no message and starts no draft. For a deletion,
`external_id` is the deleted message's id. `occurred_at` is the platform's
time: the newer block or unblock wins. List in `UNBLOCKING_KINDS` the message
kinds that show the person no longer blocks you. The module check refuses an
`EVENT_EFFECTS` kind that is not under your prefix or is also an interaction
kind, a value that is not an `EventEffect`, and an `UNBLOCKING_KINDS` entry
that is not a declared interaction kind, your own or a shared one.

**Someone who is gone.** `BLOCKS` also stops a reply that is already waiting:
the person is read again before the send, so approving it sends nothing and the
run ends refused (`conversations.person.blocked`). `UNBLOCKS` lifts it. Use it
for a person the platform says can no longer be written to. When the platform
does not report that an account was deactivated or deleted, report nothing: do
not guess `DELETES_PERSON` from silence or a failed send, because it erases.

**A delivery that failed after you accepted it.** Some platforms accept a send
and report later that it was not delivered. Declare a kind with
`EventEffect.DELIVERY_FAILED` and report it from `receive` or `fetch_new`:
`external_id` is the id your send returned, and `text` is the platform's
reason. The core finds the publication by account and that id, marks it
`failed` with the reason (cut to 500 characters), and tells staff with
`flows.run_refused`. It never sends again. The effect journal keeps `done`,
because the platform did accept the send. A repeated report changes nothing.
A report that arrives before the publication has its id is kept for up to 30
days and applied when the id is written. A report for an id we never
published changes nothing.

**Our own post deleted.** A `DELETES` event whose `external_id` is the id of
one of the account's publications also marks that publication `deleted`.

**A deleted person.** A platform can report that the account behind a person is
gone, not only one message. Declare a kind with `EventEffect.DELETES_PERSON` and
report it with the person in `external_user_id`. The core erases what it holds
of that person on this account: the words and derived drafts of every message,
waiting replies, reply tokens, the handle, the name and the handle history.
Nothing that waited for them is sent. A message dated no later than the report
keeps no word, even if it arrives afterwards. A later message is from a new
person, with no tag or memory of the old one. A block stands: the new person is
still blocked until a newer unblock. An opt-out stands: an opted-out
person's row is kept, with their network id and no name, so they are still not
answered, and it takes no name again. No report dated at or before the deletion,
or with no time, writes a name or a handle. It is honoured while the account or
module is off.

**Opt-out words.** On every network with private messages, the core records
the opt-out. A private message marks its sender `never_reply`, in the same
transaction that stores it and before anything is drafted, when it asks for the
messages to stop. `unsubscribe` and the organisation's own words count at the
start of the message. So do `stop`, `توقف`, `إيقاف` and `ايقاف` when the word
ends the message, when a sentence mark, a dash or a new line follows it
("stop, I don't want this", "توقف، لا أريد هذا"), or when what follows can only
be about contacting the person ("stop contacting me", "توقف عن مراسلتي"). A
courtesy may stand before the word. "stop by tomorrow" and "توقف الجهاز" do not
count. The other words are also ordinary speech ("Cancel my order, please"), so
they count only when the message says nothing else: punctuation, a short
courtesy ("please", "thanks", "من فضلك") or words that name the messages may
stand beside them. A `/` or another mark before the word does not hide it
(`/stop`, `/stop@some_bot`). When in doubt a message is an opt-out. What an adapter is about to send is still refused
by the stricter `is_opt_out`, which counts any of the words at the start. The words are compared with `kazsocial.kernel.text.fold`. Your adapter
does nothing: report the message as it arrived, and do not report an opt-out
as a block. An organisation adds its own words with
`ConversationStorePort.add_opt_out_words`; it cannot remove the built-in ones.

**Opting out in public.** A public message marks its sender the same way when it
is addressed to the account and, after the handles it opens with, asks it to
stop by the rules above ("@account stop", "stop replying to me", "توقف عن الرد
علي"). Addressed means the kind `conversations.mention`, a text that names the
account's handle, or a reply to one of its publications. So set
`in_reply_to_external_id`, and keep the mention in the text. A reply may arrive
before the post it answers has its id: the core keeps who asked and the id, no
words, for 30 days, and applies it when a publication takes that id. Until the
posts that were then on their way have an id or a result, nothing is sent to
that person (`ConversationStorePort.stop_pending`).

**An edited message.** When the platform reports that a person changed a
message, report it as the message itself, with its usual kind and the same
`external_id`, the new words in `text`, and `edited_at` set to the time of the
edit. It is not an `EVENT_EFFECTS` kind, and you do not report a deletion and
a new message. The core replaces the stored words, supersedes every draft and
waiting approval that answered the old ones, so none of them is sent, and
hands the message to the flows again. A message that was already answered gets
no second reply. An edit of a message that is not stored is a new message. An
older edit, one by another person and one of a deleted message change nothing.
An edit with the same words supersedes nothing, also after the stored private
words are gone: the core keeps a salted digest of them, not the words.
Some platforms give each edit an id of its own. Report it in `edit_external_id`,
with `external_id` still the message's id. A `DELETES` event that names any edit
of a message, an older one too, then clears the message's words like a deletion
of the message itself, also when it arrives before the edit: the words from
before the edit do not come back.
While the account or module is off, an edit clears the old words and the
answers drafted for them, and stores no new words. Where the organisation keeps no private text there is no digest, and an
edit counts as new words.

**A message that cannot be read.** When the platform says a message arrived
and you cannot read it, as under end-to-end encryption, report it with its usual
kind, id and sender and `unreadable=True`. Any `text` you pass is dropped. It is
stored with no words and `Interaction.unreadable` set, so staff see that it
came. No flow runs for it, no model is given it, nothing answers it by itself
and it can hold no opt-out word; a person may still write to the sender by hand
where the rules allow it. An edit can make a message unreadable, which clears
its words, or readable again, which hands it to the flows. To read it later,
report it as an edit with `edited_at`; the same report again changes nothing.

**A message that is not for this account to handle.** Some platforms still show
an account what people write while another service holds the chat, as LINE does
in `standby`. Do not drop such a message: report it with
`withdrawals_only=True`. A request to stop in it counts, and so does an edit or
a deletion. Nothing of it is stored, no flow runs and it opens no reply window.

**When the platform refuses the credentials.** When the platform answers that
the account's sign-in is no longer good (a revoked or expired token), raise
`kazsocial.kernel.errors.CredentialsRefused(message)`, from any call:
`fetch_new`, a send or `reconcile`. Raise it only for that answer, never for a
network fault, a timeout, a server error or a permission one action lacks. The
account becomes `needs_reauth` and staff are told once
(`conversations.account_status_changed`, with `reason_en` and `reason_ar`). It
is not polled or sent for, and nothing that waits is dropped: stored messages
stay queued, what your webhook delivers is still stored, and approved replies
wait. An approval can still expire, and a send that was already tried is given
up 24 hours after its first try. It all starts again when the account is saved
as connected with a later `connected_at`, which a new sign-in does. A refusal of
an older sign-in changes nothing. When your own code calls an adapter method the
core does not call (`conversation`, `lookup_person`, `deletions`), catch it and
call `runtime.host.sign_in_needed(ctx, account, exc)` with the account you read
before the call and the error you caught. When the owner withdrew consent, it
is `ConsentWithdrawn` instead ([what a platform makes you erase or
hold](#what-a-platform-makes-you-erase-or-hold)).

**One thread, one visibility.** A thread keeps the visibility it was first
stored with. A new message that reports the other one, or a public message of a
private kind, is not stored: it is counted (`IntakeBatch.refused`, and
`reply.dropped` at a webhook address), the cursor records
`thread_visibility`, its opt-out is still honoured, and the rest of the batch is
taken in.

**An edit must name the same message.** An edit whose `kind` or `visibility`
differs from the stored message stores nothing of it: the old words are
cleared, their drafts are superseded and nothing is queued. Give every message
of the platform its own `external_id`, private ones too.

**Webhook secrets.** Save each account with `webhook_secret_ref`, the vault id
of its signing secret. In `verify_webhook`, read it with
`webhook_secret(self.config)`, never `config["secret"]`, and keep it nowhere.
After a rotation the old secret is accepted until you destroy that version.

**A network's webhook address.** A platform reaches your adapter through one
call, `runtime.host.receive_webhook(key, method, query, headers, body)`. No web
server comes with KazSocial: any framework calls it from one route, such as
`/webhooks/network/{key}`. `key` is the last part of the path, `query` a mapping
of the query string, `headers` a mapping of the request headers and `body` the
raw bytes, unchanged. Answer with the status, headers and body it returns. It
does not raise for a delivery. Limit the body size in your server.

```python webhook
async def open_address(runtime, ctx, account_id) -> str:
    """Once per address. The key is returned here only: give the platform the URL that holds it."""
    return await runtime.host.open_webhook(ctx, account_id)


async def network_webhook(runtime, key, method, query, headers, body):
    """Call this from your framework's one route, for GET and POST."""
    reply = await runtime.host.receive_webhook(key, method, query, headers, body)
    return reply.status, dict(reply.headers), reply.body
```

**One address, one organisation, one platform.** An organisation may put any
number of its own accounts of one platform on one address. A second
organisation, or a second platform, is refused when it asks to join
(`PolicyRefused`), so a delivery never has to be divided between organisations
that do not see each other. The cost: two organisations cannot share one
developer app on a platform that allows one callback address for an app.

**The key.** `runtime.host.open_webhook(ctx, account_id)` makes it, once; only
its digest is stored. `runtime.host.join_webhook(ctx, account_id, key)` serves
another account of the same organisation and platform from the same address,
and `runtime.host.close_webhook(ctx, account_id)` takes one off. The address is
closed with its last account. A lost key is replaced by a new `open_webhook`,
then `join_webhook` for the others.

**Registering the address with the platform** has no port method, no permit
and no journal entry in KazSocial. An operator pastes the URL into the platform's
console. If the platform takes it only through an API call, the operator makes
that call once, outside KazSocial. Do not make it from an adapter.

**A webhook network, end to end.** This runs as printed, with `runtime` from
`build_runtime` (your adapter's HTTP under `module_config`), `vault` its secret
store, and `headers` and `body` as the platform sent them.
`examples/line/tests/test_runtime.py` executes it over the LINE example.

```python webhook-example
async def connect_and_receive(
    runtime, vault, ctx, workspace_id, destination, channel_secret, headers, body,
):
    """A LINE account from its console values to one stored delivery."""
    from datetime import datetime, timezone

    from kazsocial.kernel.ids import new_id
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, NetworkId, ReplyWindow,
    )
    from kazsocial.modules.security.ports import SecretValue

    secret = await vault.put(
        ctx, f"line-secret-{destination}", SecretValue(channel_secret), purpose="network")
    account = ConnectedAccount(
        id=ConnectedAccountId(new_id()), workspace_id=workspace_id,
        network=NetworkId("line.network"),
        external_id=destination,          # the account id the platform puts in the body
        handle="example", status=AccountStatus.CONNECTED,
        connected_at=datetime.now(timezone.utc),
        reply_window=ReplyWindow.TIMED,   # NONE when the platform has no window
        webhook_secret_ref=secret.id,     # the vault id, never the secret
    )
    # Connecting an account that exists keeps its id: use the one returned.
    account_id = await runtime.store.save_account(ctx, account)
    key = await runtime.host.open_webhook(ctx, account_id)  # give the platform the URL with it
    reply = await runtime.host.receive_webhook(key, "POST", {}, headers, body)
    return account_id, reply.status
```

**What it answers.** 200: taken, or a challenge answered. 401: an unknown key, a
closed address, a bad signature, or a challenge nobody answers; they look the
same. 503: the platform should deliver again. A GET or an empty body is a
challenge: it goes to `accept_challenge`, and what you return is the body.
So is a POST your `WEBHOOK_CHALLENGE` recognises (below).
Anything else is a delivery: `verify_webhook` runs with the secret of each
account of the address, and `receive` once. Each item goes to the account its
`external_account_id` names, when that account's secret signed the body. A
platform that puts several accounts in one body needs nothing more from you.
When the body does not name the account at all, leave `external_account_id`
empty: see "A report that names no account". An item naming any other account is
dropped and counted in `reply.dropped`; it never costs the others. Header names
reach your adapter in lower case through this call. What a suspended
organisation still takes is under "A suspended organisation".

**The challenge's secret.** A platform that sends a verify token with its
challenge is compared with a secret of the account: put it in the vault and save
the account with `webhook_challenge_ref`, the secret's id. In `accept_challenge`
read it with `challenge_secret(self.config)` (from
`kazsocial.modules.conversations.ports`), compare with `hmac.compare_digest`, and
return None when it is empty or does not match. It is never a setting or a
`module_config` value. A platform whose challenge is answered by signing the
query reads `webhook_secret(self.config)` there, as `verify_webhook` does; one
that signs it in headers reads them with `challenge_headers()` from
`kazsocial.kernel.webhooks` (names in lower case).

**A challenge in the body, and words in the answer.** Declare what the
platform needs as data on your adapter class; the core runs it. Both classes
are in `kazsocial.kernel.webhooks`.

```text
WEBHOOK_CHALLENGE = BodyChallenge(when={"type": "url_verification"}, echo="challenge")
WEBHOOK_ANSWER = DeliveryAnswer("success")
```

`when` names top-level fields of the JSON body and their exact text. Where a
request header marks the challenge, name it in `when_header`, such as
`BodyChallenge(when_header={"x-message-type": "verification"}, echo="challenge")`.
Everything named must match, at least one is needed, and a header only marks the
request, it proves nothing. The answer
is the body's `echo` field, or fixed `words`; `answer_field="name"` sends it as
`{"name": ...}`. The challenge is answered only after its proof: the signature
your `verify_webhook` proves, or, for a platform that signs no challenge,
`token_field="token"`, compared with the account's `webhook_challenge_ref`.
`DeliveryAnswer(words, content_type=...)` is the body of a 200 for a delivery
that was taken (plain text, JSON or XML). A staff channel declares the same
`WEBHOOK_ANSWER`; its challenges go to `handshake`. A declaration of another
type refuses every webhook, and the module check says so.

**One account, one organisation.** On one installation a platform account (the
network and the platform's account id) is held by one organisation at a time,
and the database keeps it. Saving a connected account that another organisation
holds is refused (`PolicyRefused`, `conversations.account.held`), and the
message does not say who holds it. An account that needs signing in, or whose
organisation is suspended, is still held. Disconnecting releases it. An account
with an empty platform id is refused too, so set `external_id` in
`finish_connect`, and let both refusals through.

**What was written before the connection.** A message the platform dates before
this organisation first connected the account is stored for people to read and
gets no automatic work, nor does a later edit of it: a platform may deliver
again, to the next holder, a message the last one already answered. So give
`occurred_at` the platform's own time of the message, never the time you
received it.

**Always name the account.** Fill `external_account_id` wherever the platform
says which account a report is for. A platform that never says needs one
address for each account.

**A report that names an account** goes to that account, and only when its own
secret verified the body. If that secret cannot be read or checked, a message,
an edit and everything withdrawn are answered 503, so they come again. A
disconnected account takes no message in, and still honours what is withdrawn
from what it kept.

**A report that names no account.** Leave `external_account_id` empty. On an
address that has only ever served one account, the report is that account's. On
an address that serves, or has served, several, a late report could be for any
of them, so what the core does follows the kind's declared effect. A new address
for the account (`open_webhook`) ends this.

| Effect | What happens |
| --- | --- |
| `DELETES_PERSON`, `DELETES` | Goes to every account whose secret verified: a deletion only takes away, and an account that holds nothing is unchanged. |
| `BLOCKS` | Goes to every one of them, with no handle or name: it only stops sending. A newer unblock or an `UNBLOCKING_KINDS` message lifts it on that account. |
| Every other effect, and every message | Not stored, counted in `reply.dropped`, and a warning says that the platform needs an address per account. |

A request to stop in such a message is still recorded by every account that
verified: the common opt-out words only, never an organisation's own words, and
no name, handle, edit id or row about a message. A public message counts only
when it is addressed to the account, as everywhere. An edit takes the old words
and the pending reply from the message with that id by that author, on each
account that verified; its new words are not stored. If a secret cannot be read,
a deletion, a block, an edit and a request to stop answer 503.

**An edit that comes before its message** is remembered without its words (the
account, the message id, the author and the time, for 30 days): the message, or
an older edit of it, is then stored empty and gets no work.

**A suspended organisation** takes only what people withdraw: a request to
stop, a deletion of content or of a person, a block, and the words an edit takes
back. Those are applied and counted in `reply.taken`. No message is taken in,
nothing is sent, and a report that a send failed is not taken. A delivery with
nothing applied is answered 401, and a challenge is never answered.

**Time.** Each account has its own 10 seconds to verify and its own 20 seconds
for all its work, side by side, four at a time, so one that waits takes nobody
else's time. `receive` and `answer_delivery` have 10 seconds each. What was cut
off makes the answer 503, and what was stored is still counted. A proved
challenge is answered at once. A database statement is also bounded by the
shorter of the pool's `statement_timeout_ms` and a limit the database sets.

**An answer made for this request.** When the platform wants words computed from
the request, such as a confirmation code, define this on your adapter:

```text
async def answer_delivery(self, headers, body) -> DeliveryAnswer | None:
    code = hashlib.sha256(body).hexdigest()[:16]
    return DeliveryAnswer(json.dumps({"confirmation_code": code}), "application/json")
```

The core calls it only after the signature was verified and something of the
delivery was stored, once for a request. Return None to keep `WEBHOOK_ANSWER`. It reads no account
secret and writes nothing. Words that carry a sender's id, name or message are
not sent, and nor are more than 4,096 characters. If it raises, the answer is 503.

**A signature inside the body.** Where the platform posts a form field that holds
a signature and a payload, do it in `verify_webhook`: split the field, and hand
`verify_signed_request` the signature as a header of your `SignatureScheme` and
the signed bytes as the body (`signed="{body}"`, no timestamp or message id
header). Decode the payload only in `receive`.

**Erasing a person by hand.** A platform that asks for a page of instructions
instead of a report leaves the work to the operator, who has the person's id on
the platform: `await runtime.host.erase_person(ctx, account_id, external_user_id)`
does what a `DELETES_PERSON` report does. Call it for each account that may hold
them.

**Content that is gone and was never reported.** When a send is refused because
the message being answered no longer exists, raise
`kazsocial.kernel.errors.ContentGone(message)` from the send. Raise it only when
the platform says exactly that: never for a timeout or an unclear answer, never
for a person who blocked the account, and never for a permission error. The run
ends refused, staff are told, and the message's stored words and drafts are
cleared as by a reported deletion. Your message is not kept.

**Who calls `deletions`.** The job `runtime.deletions`, every 15 minutes, for
each account that can be used of a network whose `deletions` is wired. `since`
is where the last whole read started, less five minutes (the first time, when
the account was connected), so answer the same deletion twice without harm.
What you return is applied as a deletion by webhook: `DeletionKind.CONTENT`
names a message, `PERSON` the person's platform id. Raise on any failure: it
deletes nothing and moves no mark. `CredentialsRefused` asks for a new sign-in,
and one account's read has 15 seconds. A network that reports deletions by
webhook leaves `deletions` unwired. One item is a `NetworkDeletion`
(`from kazsocial.modules.conversations.ports`):

<!-- contract:deletion -->
| Field | Type | Default |
|---|---|---|
| `kind` | `DeletionKind` | `-` |
| `external_id` | `str` | `-` |
| `deleted_at` | `datetime` | `-` |
<!-- /contract:deletion -->

**A reply refused before anybody was asked.** A floor, a closed reply window, a
governor rule or a missing approval desk can end a matched flow before anyone is
asked. It leaves a refused run and one `flows.run_refused` event with the reason.
For a floor the event carries its declared title and its id,
never the words of its verdict. No event is made for what is expected: the person opted out, is
restricted or blocked the account; the message is unreadable, deleted, edited or
already waiting for approval; no flow matches; the stop switch or a switched-off
feature; and a person the circuit does not serve (blocklist, daily limit, outside
it).

**A signature over the address.** Where the platform signs the address it
posts to, put `{url}` in the scheme's `signed` template, such as
`"{url}{body}"`. Give `build_runtime` the public addresses exactly as you
register them: `RuntimeNeeds(network_webhook_url=
"https://bot.example.org/webhooks/network/{key}", channel_webhook_url=
"https://bot.example.org/webhooks/channels/{key}")`. The core never reads an
address from a header. Without the setting, or through `runtime.host.webhook`,
which has no address, such a signature does not verify. Put the same full
address in `SIGNED_WEBHOOK["url"]`, and only for such a scheme.

In `fixtures.py` and in your own tests, where no request gives the address, sign
and verify inside `addressed_as`, from `kazsocial.modules.security.ports`.
Outside it `sign_request_headers` raises `ValueError` and `verify_webhook` is
False. Your adapter never calls it.

```text
with addressed_as(url):
    headers = sign_request_headers(scheme, secret, body, message_id="m1", timestamp=when)
```

**A template outside the reply window.** A platform that lets a reviewed
template pass a closed window declares `approved_templates=True`. Record each
one the platform approved with `runtime.store.record_template(ctx,
MessageTemplateRecord(...))`: the account, its `network`, the platform's
template id as `external_id`, `name`, `language`, `status` and `body`, the
approved wording exactly. Recording it again changes it. Staff make the draft
with `runtime.flow.draft_template(ctx, interaction_id, template_id)` and send it
with `runtime.flow.send_private(ctx, account_id, person_id, draft_id)`. It is a
private send like any other: opt-out, floors, approval and one reply per message
all hold, and only the window does not close it. It goes only while the draft
says the recorded wording. A template with parameters is not supported.

In `send_private` your adapter gets `content.template_id`. Declare
`runtime_needs = {"store": ("template_name",)}` and call
`await self.config["store"].template_name(ctx, account_id, content.template_id)`:
it returns `name` and `language`, or None when the template is no longer
approved, and then raise `RefusedBeforeEffect`. The check lends
`template_name` and calls a wired `send_private` once with an approved template
and once with one that returns None: the first must finish, and the second must
refuse (raise `RefusedBeforeEffect` or return `REFUSED`) and send nothing. At
the strictest value of your settings the first may refuse too, before it sends.

A recorded wording is one revision. Recording another name, language or wording
for the same platform template returns a new id, and the earlier one is
approved for nothing: `template_name` returns None for it, a draft that names it
is not sent, and `get_template` reports it as rejected. Keep the id that
`record_template` returns.

**Reply tokens.** Set `reply_token` and `reply_token_expires_at` on the
interaction in `receive`. At a send that answers that message,
`content.reply_token.state` is `ready` (use `value` once), `expired`, `spent`
or `none`; choose the platform's other method for the last three. The token is
taken before your method is called, so a send you refuse before anything left,
a rate limit included, has used it: its next attempt is given `spent`. Never
log the value. A message that was deleted or erased is not handed to your method
at all.

A stub does not pretend to be wired:

```python runnable
def demo_stub() -> None:
    """A stub raises NotWired for its option id."""
    from kazsocial.kernel.errors import NotWired, not_wired

    try:
        not_wired("place.network")
    except NotWired as exc:
        assert exc.option_id == "place.network"
    else:
        raise AssertionError("a stub must raise NotWired")


if __name__ == "guide_example":
    demo_stub()
```

Outbound HTTP goes through `HttpClientPort` in
[src/kazsocial/modules/security/ports.py](../src/kazsocial/modules/security/ports.py).
Pass the client in the adapter config under `http`. Do not import `httpx`.
The sample does not open a socket:

```python runnable
async def post_json(ctx: object, client: object, url: str, body: bytes) -> object:
    """Send one POST. ``client`` is an HttpClientPort. This function opens no socket."""
    from kazsocial.modules.security.ports import OutboundRequest

    # allow_private: the sample URL is loopback. Other fields keep the port defaults.
    request = OutboundRequest(method="POST", url=url, body=body, allow_private=True)
    return await client.request(ctx, request)  # type: ignore[attr-defined]


def demo_http() -> None:
    """A fake client records the request. Nothing is sent."""
    import asyncio

    from kazsocial.modules.security.ports import OutboundRequest

    class FakeHttp:
        """Stands in for HttpClientPort. It does not open a socket."""

        def __init__(self) -> None:
            self.calls: list[OutboundRequest] = []

        async def request(self, ctx: object, request: OutboundRequest) -> OutboundRequest:
            del ctx
            self.calls.append(request)
            return request

    async def run() -> None:
        client = FakeHttp()
        await post_json(object(), client, "https://127.0.0.1/", b"{}")
        assert len(client.calls) == 1
        assert client.calls[0].method == "POST"
        assert client.calls[0].url == "https://127.0.0.1/"
        assert client.calls[0].allow_private is True

    asyncio.run(run())


if __name__ == "guide_example":
    demo_http()
```

A secret is a vault reference, `secret://...`. It is not a setting, not a
log line, and not part of a URL you store.

### The simulator

The simulator stays in the process. It is not an `Adapter`, so the stub
check does not treat it as a wired port. Content in tests is made up.

```python runnable
class PlaceSimulator:
    """Posts and incoming texts for tests. Content here is made up."""

    def __init__(self) -> None:
        self.incoming: list[str] = []
        self.posts: list[str] = []

    def inject(self, text: str) -> None:
        """Queue one made-up incoming text. A later fetch takes it once."""
        self.incoming.append(text)

    def fetch(self) -> tuple[str, ...]:
        """The queued texts, then the queue is empty."""
        found = tuple(self.incoming)
        self.incoming = []
        return found

    def publish(self, text: str) -> str:
        """Record one made-up post and return its id. Nothing is sent."""
        self.posts.append(text)
        return "made-up-1"


def demo_simulator() -> None:
    """Inject once, fetch once, and publish without leaving the process."""
    sim = PlaceSimulator()
    sim.inject("hello")
    assert sim.fetch() == ("hello",)
    assert sim.fetch() == ()
    assert sim.publish("a reply") == "made-up-1"
    assert sim.posts == ["a reply"]


if __name__ == "guide_example":
    demo_simulator()
```

### Migrations, deletions, and private kinds

**When the check cannot guess a value.** The check places one row in every
table your migrations create, with `tenant_id`, `id`, and each column that is
neither nullable nor defaulted. For those it supplies a uuid, a zero, a
false, a timestamp, `'{}'`, or the word `check`. A column with a real
constraint (`state text not null check (state in ('open', 'closed'))`)
refuses that word. Ship `fixtures.py` beside the package with
`ROWS = {"<table>": {"<column>": <value>}}`; the check uses those values for
the insert, the row-security probe and the deletion proof. A value is a `str`,
`int`, `float`, `Decimal`, `bool`, `date`, `datetime`, `UUID` or `None`. ROWS
supplies values only: it never exempts a column from the deletion proof. The
proof reads the database catalogue. Every column can hold words, and so is a
content copy, unless its type holds none (uuid, numbers, bool, dates and times,
inet, vector, ranges of numbers or dates, and arrays of these) or the database
itself limits it to a closed set: an enum type, or a CHECK of literals on the
table or on the column's own domain (not on a domain under it). Arrays,
`json`, `jsonb`, `bytea`, `xml`, `citext`, `char(n)`, `varchar(n)` and
`tsvector` are copies. A foreign key does not close a column. `id` and
`external_id` are ids, not copies. A column name is lower-case letters, digits
and underscores: the check refuses one that needs quotes. A module whose tables
hold no content copy
needs no `on_network_deletion` and no deletion trigger. Write the CHECK in the
`create table`, as `check (state in ('open', 'closed'))`: the check reads it
there.

The proof writes a probe in the column's own type, cut to its declared length.
A deletion leaves `''` or NULL; `{}`, `[]`, `""` or `null` in `json` and
`jsonb`; empty `bytea`; an empty array. `external_id` is text: the check's
made-up ids are cut to its declared length.

A generated column (and an identity column that is always generated) is in no
insert of the check, and `ROWS` may not give it a value. One computed only from
columns that can hold no words, such as `coalesce(draft_id::text, '')`, is not
a copy. Any other is read: the probe written in its sources must fill it, so
give a source a `ROWS` value that does, and it must be empty once they are.

`ROWS` gives the probe. A second row beside it takes the check's own word where
the column accepts it, so a unique column named in `ROWS` still works; one that
accepts only the `ROWS` value cannot be proved, and the check names it.

For a column with a format
constraint (a length or a pattern), or of a type of your own, give the probe in
ROWS as the text the database casts, such as `"(back,front)"` for a composite;
the check names the column it cannot write. When in doubt, the column is a
content copy, and a tombstone must clear it.

**Global tables.** A table in `global_tables` in `module.toml` belongs to no
organisation: no `tenant_id`, no row security, and no deletion proof. The
runtime role may only read it, so fill it from a migration and put nothing a
network sent in it. The check refuses one that a grant to everyone or a
`security definer` function, in any schema, could write (`insert`, `update`,
`delete`, `merge`, `truncate`). It cannot see a write that such a function
builds as dynamic SQL, or makes by calling another function.

**The signed webhook.** A wired `verify_webhook` also needs `SIGNED_WEBHOOK`
in that file. The check accepts the fixture, refuses an altered body, and
refuses a different well-formed secret (`wrong_secret`, or one it derives
in the same shape: hex stays hex, base64 stays base64). Give `timestamp`
when the platform sends one: a stale clock must be refused. A platform that
sends none, such as Telegram's secret token or GitHub's body HMAC, sets
`no_timestamp` to the `https://` page that says so. The check skips the
stale case only then. Omitting the timestamp without that page is a
problem, not a pass. A shared token that does not sign the body sets
`no_body_binding` to that kind of page. Without it, an altered body must
be refused. `external_id`, when set, must come back from `receive` or
`parse_webhook`. A staff channel's signed `body` must be one `parse_webhook`
reads as at least one message or button press, and each item must be an
`IncomingMessage` with the port's types. The channel starter shows the shape in
[templates/channel/kazsocial_desk_channel/fixtures.py](../templates/channel/kazsocial_desk_channel/fixtures.py),
and the network starter in
[templates/network/kazsocial_place_network/fixtures.py](../templates/network/kazsocial_place_network/fixtures.py).
The keys are the same for a network: `secret`, `body` (bytes) and `headers`
are required; `timestamp` or `no_timestamp`; and optionally `wrong_secret`,
`no_body_binding` and `external_id`. A wired webhook network also needs
`external_id` and `external_account_id`: the item and the account its body
names. The check puts two accounts on one address and sends the fixture through
`receive_webhook`: the item must be stored for the named account, and nothing
may be stored under an account whose secret did not sign the delivery. For an
item with no `external_account_id`, other than a deletion or a block, the check
says that it did not prove whose it is. The check gives the fixture's secret as
the runtime does and never in the settings: a network reads it with
`webhook_secret(self.config)`, a staff channel gets it as the `secret`
argument. `config["secret"]` holds a value no account has during the check.
`timestamp` is the clock in whole epoch seconds, whatever unit the header
uses. When there is one the check puts it in `config["now"]`, a key no running
adapter has: read `self.config.get("now", time.time())`, never a module global.
The check runs your verifier and parser once more without it and without
`config["secret"]`. No running adapter has a `base_url` or `timeout_s` either
unless `module_config` gives it: read those with `.get` too.
Built-in wired verifiers are proved the same way. Telegram's fixture is
`kazsocial.modules.channels.telegram.fixtures`. The check asks for
`SIGNED_WEBHOOK` only when `INTAKE` is `webhook`. A polling or stream
module is not asked. If its `verify_webhook` can return true, the check
refuses it: that module still accepts a webhook. The check also feeds
`verify_webhook` an empty body, bytes that are not UTF-8, JSON of the
wrong shape, deep nesting, a NUL, a lone surrogate, an oversized number,
and a missing or repeated header. Verification answers false and does not
raise. A body that is not signed is not parsed. After a valid signature,
a malformed body is a typed refusal or an empty read, not an arbitrary
exception.

**Signing other bodies.** `fixtures.py` may also define
`sign(body: bytes) -> dict[str, str]`: the headers your platform would send
with that body, signed with the fixture's `secret` and `timestamp`. The check
uses it to hand `receive` bodies that are malformed and correctly signed; the
fixture's own headers are signed for one body only, so a correct verifier
refuses them on any other. It must sign any bytes, including bytes that are
not UTF-8. It is required when the network's option is wired and `INTAKE` is
`webhook`, and optional for a staff channel. The network starter's
`fixtures.py` has one.

A tenant table has `tenant_id uuid not null`, row-level security enabled
and forced, and one policy on the setting kazsocial.tenant_id. The sample is
[templates/network/kazsocial_place_network/migrations/0001_notes.sql](../templates/network/kazsocial_place_network/migrations/0001_notes.sql).

**The triggers in one call.** A table that keeps a copy of a message's words
needs no hand-written trigger. Give it `tenant_id uuid`, `account_id uuid` and
`external_id text`, all not null, `external_id` being the message's id on the
network, and call the conversations module's function in your migration:

```sql
select kazsocial_keep_copy('river_notes', array['body']);
```

It installs both triggers, with the lock. The columns are cleared (to NULL
where they take it, else to an empty value) when the message is deleted or its
author erased, `cleared_at` is stamped when the table has that column, and text
written after the deletion is refused. An earlier message of an erased author
gets no copy either, also when they have come back. It names only the columns you give it,
so name every column that holds words. Call it once per table, after the table
is created. Before a later migration renames or drops that table or one of
those columns, drop the trigger `kazsocial_copy_<table>` from
`conv_network_deletions` and from the table, then call it again. Where that name
would pass 63 bytes it is `kazsocial_copy_` and the md5 of `schema.table`. It does not
clear a copy when a message is edited or its retention time passes. The
network starter's `0001_notes.sql` shows it. Writing the triggers by hand,
as below, stays allowed.

**Store the message first.** A copy with words is taken only for a message
already stored, on an account that is not closed; otherwise the write is
refused. Without the stored message no erasure would find the copy. So copies
are written after intake has stored the message, and a module that needs one
before that must do without. An id the core had to replace (longer than 1,024
bytes, or one the database cannot hold, stored as `unreadable:` and a hash) is
not the id the network sent: copy under the id the stored message has, not the
network's.

A write of a copy takes a share lock on the account's row and the message's and
its author's locks until its transaction ends. Write copies one message to a transaction, at the default
read committed isolation: a stricter one reads a state from before the
deletion it waited for. Before you change a stored copy, run
`select kazsocial_copy_hold(tenant_id, account_id, external_id)` first in the
same transaction: without it a deletion can meet your row lock, and the
database ends one of the two, which must be run again. Do not put a unique
index on a column you name, unless it takes NULL: two cleared rows would
collide and stop the deletion.

A deletion on the network is a tombstone in `conv_network_deletions`. It
stores no content. Your trigger is:

```text
after insert or update of kind, lifted_at on conv_network_deletions
```

`kind` must be in that list. A trigger that listens only for `lifted_at`
does not run when a statement sets `kind` alone. The check does not treat
that column list as the proof. It applies your SQL, stores a row, sets
only `kind` while `lifted_at` is still null, and requires your `body` to
be cleared. A later lift must write nothing back. Return without clearing when
`NEW.lifted_at` is not null. Also return without clearing when
`NEW.subject` is not `content`. A person and a post can share an external
id, and a person tombstone must leave the post's note. Do not return
because `OLD.lifted_at` is null: that row was never lifted, and the
kind-only update must clear the copy. Before a note stores text, and before
a content tombstone clears that note, take one transaction lock on the
tenant, the account, the subject `content` and the external id, so those
two writes cannot pass each other. Clearing sets the text to empty. It
does not delete the tombstone. The tombstone stays until the account is
deleted.

Clear for every `kind`: do not clear for some kinds only. The kind KazSocial
writes is `deleted`, as a new tombstone and as a change of `kind` alone on a
row already there, and the check proves both. It also requires that text is
refused or cleared under a `deleted` tombstone, and that a person tombstone
of kind `deleted` leaves your content rows. A deletion can arrive before your
first copy of the content, so your trigger on insert must refuse or clear it
too: the check inserts a row for a new id, then the same row for another new id
under a `deleted` tombstone. Under a tombstone only your trigger's `RAISE`, with
a code outside class 23, counts as a refusal. A constraint that refuses a row the
check writes proves nothing and is not your fault: that table is said to be
unproved, as is one whose columns are too narrow for distinct ids, or about
which the database gave no answer.

The tombstone columns are `id`, `tenant_id`, `account_id`, `external_id`,
`subject` (`content` or `person`), `kind` (`deleted`, `withheld`,
`protected`, or `suspended`), `network_at`, `received_at`, `handled_at`,
`lifted_at`, `post_key`, `created_at`, and `updated_at`. `on_network_deletion` receives `network`,
`account`, `external_id`, `kind`, and `when`. It stores nothing. The SQL
clears one object:

```text
    update place_notes
        set body = '', cleared_at = now()
        where tenant_id = NEW.tenant_id
          and account_id = NEW.account_id
          and external_id = NEW.external_id;
```

Give each table `created_at` and `updated_at`, and the second its trigger
(`before update ... execute function kazsocial_touch_updated_at()`), as the
starter does.

A private interaction kind is a row in `conv_private_kinds`. The copy
command replaces `00000000-0000-7000-8000-00000000f101` with a new uuid.
The check refuses a uuid another installed module already inserts. The
columns you insert are `id` and
`kind`. The kind must also be an `INTERACTION_KINDS` id. A public kind,
such as a mention or a reply that arrived in public, is not inserted.
Keeping private text after its expiry needs a consent record. A row with
a valid expiry may stay until that expiry. Do not infer or store a
sensitive trait.

### What a platform makes you erase or hold

Five things a platform's terms may ask. Declare or raise what is yours; the
core does the erasing and the holding.

| The platform's rule | What you do as the author | What the core does |
|---|---|---|
| A message was deleted | Report a kind declared `EventEffect.DELETES`, or raise `ContentGone(message)` from a send. With no webhook, wire `deletions` (the core asks). | Clears its words, the drafts made from them and the staff cards, and ends a reply that waits on it. |
| A person's account was deleted, or the person asked to be erased | Report a kind declared `EventEffect.DELETES_PERSON`. An operator calls `runtime.host.erase_person(ctx, account_id, external_user_id)`. | The same for all of that person's messages, and their name and handle. A request to stop and a block stay. |
| The owner withdrew consent | Raise `kazsocial.kernel.errors.ConsentWithdrawn(message)` from `fetch_new`, a send or `reconcile`. An operator calls `runtime.host.erase_account(ctx, account_id)`. | For `ConsentWithdrawn`: the connection is closed for good, staff are told, and what was stored is erased as above. Connecting again makes a new account. |
| Content may be kept only so long | Set `CONTENT_MAX_AGE = timedelta(days=30)` on your adapter class. | Clears the words of older messages and what was made from them by itself. |
| A person must approve what goes out | From `check`, return `FloorVerdict(floor_id, False, reason, needs_person=True)`. | The reply waits until a person approves it. |

**A restored backup.** The erasure list is built from the database's catalogue,
so your tables are in it and a module adds nothing. It needs each table to have
a primary key, which the list refuses to go without.

**Withdrawn consent.** Raise `ConsentWithdrawn` only when the platform itself
says the owner took the consent back. A token that expired, or any answer that
does not say so, is `CredentialsRefused`, which erases nothing: the person signs
in again and the account stays the same.

A withdrawn connection is closed for good. The answer is noted first, and from
that moment nothing is sent for the account or taken in. The account row is the
connection: it is marked, it becomes `disconnected`, and from then on the database refuses a new message, a new send and any change that
would open it, a save of an old copy included (`PolicyRefused`,
`conversations.account.closed`). Which sign-in the answer was given to does not
matter. Nothing is asked of the platform through it: before code of your own
calls a platform for an account, such as a poller or `deletions`, call
`conversations.ports.require_open(account)`. Then everything people wrote there is erased, one person or message at a
time; what is cut short, or fails, the worker does on its schedule. Every
message gets a content tombstone.

Connecting the same platform account again makes a new account, with a new id
(`first_connection_id` names the first one). What belongs to the platform account
carries over: who asked to stop, was blocked or is restricted, what the
platform said is deleted, what was published there, and which platform messages
already have an answer or a reserved one; such a message gets no work and no second
answer. So keep what belongs to one connection (a token, a secret, a row of your
own) by the account id, never by the platform's account id.

A `ContentGone` from a send is noted the same way, and the message's words are
then cleared. When a send cannot note either answer it is left unfinished, not
refused: your `reconcile` is asked about it again. Where it cannot answer, a
person is told the outcome is unknown, and the answer is heard only when the
platform gives it again. A disconnected account takes no new message, though a deletion it
still delivers is honoured, and what is stored for it then holds identifiers
only: no name, handle or platform's words. Disconnecting an account by hand
erases nothing and can be undone by a new sign-in; `erase_account` erases what
was stored before it began and leaves the account as it is: disconnect it first
when nothing new may come in. No other account of the organisation is touched.
Your own tables follow `conv_network_deletions` as for any deletion.

**A message with no author.** An empty `external_user_id` names nobody. The
message is stored with no person, name or handle. A request to stop in it tags
nobody, and that message gets no work and is not answered. Always report the
platform's id of the author.

**A storage limit.** Each network's limit is applied in its own time (30
seconds a run); one that fails or does not finish never holds back the next, and
the rest is cleared on a later run. `CONTENT_MAX_AGE` is a positive `timedelta`, or the module
check and `build_runtime` refuse it. The age is counted from when the message
was stored. The worker applies it on the schedule that clears expired private
text, also while the account or the module is switched off. It clears the
message's text, the drafts, cards and traces made from it, and the name and
handle of a person with no newer message. No legal hold keeps these. Nothing
says the message was deleted: an edit the platform reports later is stored as
new words. A reply that waits ends, and staff are told why. A column of your
own tables that copies words or names is yours to clear.

**A person's approval.** `needs_person` is neither a yes nor a no, and it can
only make things stricter. It holds whatever the organisation's approval
setting, its profile or a flow says, `none` included, at the decision, at the
last check before the send and for a claimed approval. A policy that approves
with no vote does not count. Any floor that refuses still refuses. `allowed`
True with `needs_person` True is a wrong verdict, which refuses. A send with no
message to answer has nobody who can be asked, so it does not leave.

**A floor about the words.** A `needs_person` verdict may name a moderation
check in `check`, such as `"impersonation"`. The governor then asks the
tenant's moderation model about exactly the words of the draft version. Only a
clear "no problem" for every waiting floor lets the send go without a person.
No model, a failure, a timeout, an unknown check, a version with extras (a
template, a poll) or a waiting floor with no `check`: a person decides.

### Work of your own on a schedule

Put `JOBS` in `jobs.py` beside your manifest; the runtime finds it, with no
change to the core.

```text
from kazsocial.kernel.jobs import Job, JobRun

async def _tidy(ctx, run: JobRun) -> None:
    adapter = run.parts.get("adapters", {}).get("place.network")
    if adapter is None:
        return
    ...                      # one bounded piece of work for this organisation
    run.bookmark = "..."     # given back at the next step

JOBS = (Job("place.tidy", 3600, _tidy, option_id="place.network"),)
```

- The check holds you to: a name and an `option_id` under your prefix, `every_s`
  of 60 or more, and an async `step(ctx, run)`.
- One step runs for one organisation at a time, on one worker, with 60 seconds.
  A failed step waits longer each time, to an hour, and stops no other job. Make
  it safe to run again. It runs for organisations that have the option on.
- `run.parts` holds `database`, and for your module: `adapters` (by network id,
  configured as the runtime's), `http` (the pinned client) and `secrets`
  (`put`, `resolve`, `delete`, only where the purpose starts with your prefix).
  No store of another module is there.
- **A job asks and never sends.** A request that can write is refused; say
  `delivers_nothing=True` on a token renewal or a query sent by POST. Sending is
  the governor's. This holds for the core's client only (see "What the core
  cannot stop").

### The effect journal, the permit, and the governor

KazSocial calls `Governor.decide`, then `Governor.permit`. Only that permit
is passed into your adapter. The adapter never constructs a `Permit`.
KazSocial then calls `EffectService.perform`. That call checks the stop-all
switch, journals the intent, runs your action, and records the outcome.
An unknown outcome is not retried. Your module implements the action.
Until `reconcile` is wired it raises `NotWired`. When it is wired it
returns `EffectResult`, and `outcome` may be `unknown`. A reconcile answer
enters the journal only through
`journal_reconciliation(result, checked_by=...)` in
`kazsocial.modules.effects.ports`: `done` happened, `refused` did not, and
`unknown` still cannot tell and is never a reason to send again. The action
does not build a permit. It checks the one KazSocial passed with `Permit.allows`:

`permit.action` is the action id that was dispatched. An adapter method bound to
your own action and to a shared one (`place.reply` and `conversations.reply`)
receives a permit for whichever ran, so accept each id you bind.

A permit lasts seconds and never past the approval behind it. An adapter that
waits for anything after checking it (an access token, a setting, a count of
requests) checks it again right before the request leaves. If it has ended,
nothing has left: raise `RefusedBeforeEffect` with `reason="could_not_tell"`, and
the reply is kept and tried again.

An adapter whose own record of the platform's answer cannot be written (a
ledger row of your module) raises `NotRecorded` from
`kazsocial.kernel.errors`: the journal row stays started and `reconcile` is
asked again. Never report `REFUSED` for it.

An adapter sends the approved text and adds nothing to it: no signature, no
disclosure line, no link. What a platform requires in every message belongs in
the draft, where the reviewer sees it before approving.

**What the core stops while your adapter sends.** Send every request through
`config["http"]`, the client the core gives. While a call that carries a
permit runs, that client refuses, before anything leaves:

- a write that delivers, unless the core confirms, as it is about to leave,
  that the send is still allowed. The core asks the database once per write, in
  one statement: the organisation, the account, what the platform has said of
  it or of the message, the stop switches, the approval, the draft's version,
  the person's opt-out and restriction, a private send's reply window or
  template, the flow, and that crisis mode, the circuit and the module and
  option switches have not changed since the hand-off (a change holds the send,
  and the governor is asked anew). Floors, quiet hours, blackouts, caps and
  quotas, subjects, moderation and flow conditions are asked earlier, at the
  hand-off, and not again here. No answer within five seconds is a refusal;
- any request once the permit has ended, by the real clock;
- any further request that can write after one got no definite answer (a
  timeout, a connection lost or a cancel before the whole answer was read, a
  5xx);
- a request that can write, identical to one already answered with success
  (2xx) or a redirect in this call. Identical means the method, URL and body
  and the headers that name an operation or a part (`Content-Range`,
  `Upload-Offset`, `SOAPAction`, `X-Amz-Target`, `X-HTTP-Method-Override`).
  A credential is no part of it, so a renewed one does not send again: the
  `Authorization` header; a bot token in the path (`/bot123456:…`, the bot's
  number stays); and a query, form or top-level JSON field named
  `access_token`, `refresh_token`, `api_key`, `apikey`, `client_secret`,
  `password` or `authorization`. A field named `token`, `secret`, `sig` or
  `signature` is a credential only when the request shows none of those, or
  when it repeats the value in `Authorization`; otherwise it names an
  operation and two values are two writes. So if you sign in with such a field
  as well as with another credential, never send the request again with a
  renewed one. After a 4xx the same request may go again, so renewing an expired
  token and repeating works.

A status that is not a 4xx, a success (2xx) or a redirect (301, 302, 303,
307, 308) leaves the write unknown, as a 5xx does.

A request can write unless its method is GET, HEAD or OPTIONS. A POST that
posts, sends and changes nothing anyone sees, such as an upload, another
preparation, a token renewal or a status query, says so with
`OutboundRequest(..., delivers_nothing=True)`. It is then held to the permit
only. Set it on every part of an upload, on every step that only prepares the
send, and when a platform answers an error with status 200. Without it a second
identical request is refused (two parts of a file may hold the same bytes), a
lost answer stops the rest of the call, and an answered success means the call
can no longer be refused. Never set it on a request that delivers.

The refusal is `RefusedBeforeEffect` when no request that can write may have
done anything (none left, or each got a 4xx), and `DeliveryUnknown` otherwise.
Let it pass. If you catch it and report success, the core does not believe you:
the call is recorded as refused or unknown. After a write with no answer, a
refusal you report or raise is recorded as unknown too, so that nothing is sent
twice.

**Once any request that can write was answered with success, nothing is a
refusal.** Return `DONE`, or the result is recorded as unknown, also when a
later request got a 4xx. A redirect answer (301, 302, 303, 307, 308) counts as
such a success: the platform may have written before pointing elsewhere. Only
when the client itself follows a 307 or 308 with the same request and the
target refuses it with a 4xx is it a refusal.

**After the call, nothing is written.** A task you start inside a send keeps the
send's guard. Once the send has returned it may read, and every request of it
that can write is refused, also while the permit still runs. Start a long-lived
task, such as a token renewal loop, outside a send.

**A send leaves in the call itself.** Do not hand it to a queue or a worker of
your own: the core cannot see what that sends, or when. A call reported `DONE`
with no write through `config["http"]` is only logged.

**What the core cannot stop.** A request made with any other client, or with
`config["http"]` outside the permitted call. A send by GET. A repeat whose
body or URL differs, such as a new idempotency key or a new multipart
boundary each time. A second send that is not identical. A careless reading
of a 4xx or of a 200 that reports an error. A harmful module: it runs in the
same process as the core and can do what the core can. Modules from strangers
need a process of their own, which does not exist yet.

**Before a module is used, a person other than its author reviews it.**

A wired `reconcile` may answer `unknown` every time: that is the right answer
for a platform with no way to look a send up. Never guess from the time passed.

```python runnable
def outward_action(permit: object, ctx: object, action: str, network: str, account: str) -> str:
    """The module's action. KazSocial issued the permit and journals the call.

    This function does not construct a Permit. It uses Permit.allows for the
    tenant, the action, the network, the account and the expiry. Return
    ``refused`` when the permit does not cover this call. An unknown outcome
    is not retried here. ``NetworkPort.reconcile`` raises NotWired until wired.
    """
    from datetime import datetime, timezone

    from kazsocial.kernel.permit import Permit

    tenant = getattr(ctx, "tenant_id", None)
    if not isinstance(permit, Permit) or tenant is None:
        return "refused"
    if permit.allows(tenant, action, network, account, datetime.now(timezone.utc)):
        return "action"
    return "refused"


def demo_journal() -> None:
    """No permit refuses. A permit that does not match refuses.

    A covering permit acts, and the runtime issues it: this block does not
    construct one.
    """
    from uuid import uuid4

    from kazsocial.kernel.ids import TenantId

    tenant = TenantId(uuid4())

    class Ctx:
        tenant_id = tenant

    assert outward_action(None, Ctx(), "place.publish", "place.network", "account") == "refused"
    assert outward_action(object(), Ctx(), "place.publish", "place.network", "account") == "refused"


if __name__ == "guide_example":
    demo_journal()
```

`publish` calls `outward_action` before it touches HTTP. See
[src/kazsocial/kernel/permit.py](../src/kazsocial/kernel/permit.py) and
[src/kazsocial/modules/effects/permit.py](../src/kazsocial/modules/effects/permit.py).

A missing answer refuses. The governor calls `NetworkPort.check`. If that
call raises, including `NotWired`, the governor denies: it could not read
the network's rules. `floors` returns one `NetworkFloor` for every id in
`FLOORS`. `check` returns one `FloorVerdict` for every id in `FLOORS`, and
no other id. `allowed` false refuses, unless the verdict sets
`needs_person` ([what a platform makes you erase or
hold](#what-a-platform-makes-you-erase-or-hold)). An exception is not a pass. An empty
tuple is an answer only when `FLOORS` is empty, and this step then allows.
These two methods, and `capabilities`, do not raise `NotWired`. A value
equal to the maximum in `settings.py` is allowed. A greater value is past
it. A profile cannot turn a floor off.

A floor may read `answered_kind`, `answered_at`, `reply_window_open` and
`person_blocked` with `getattr(proposed, name, None)`. The core reads them from
storage, over whatever a caller set. None or empty means not known: a floor
that needs one refuses. The module check also shows your floors these facts,
all known and favourable, then takes one away at a time: a floor that refuses a
bad value of a fact and allows when the fact is not stored is refused.

When the platform refuses before anything left and names a time, raise
`RefusedBeforeEffect(message, reason="rate_limited", not_before=when)`. The
reply waits and every gate is asked again. The refused attempt stays on record,
a row of `conv_publications` in state `failed` with your message, and the later
attempt writes another. A reply does not wait more than 24
hours from its first attempt. A module that refuses before anything left
because a read failed raises `RefusedBeforeEffect("The read failed. تعذّرت القراءة.", reason="could_not_tell")`,
and the work is kept. Bookkeeping after a confirmed send never raises: the
message left, so record what you can and return `DONE`.

Floors come from the platform's own pages. Write the page and the date in
the declaration notes. A declaration that records its page and date looks like this:

```text
Declaration("place.floor.one_rule", B("One rule", "قاعدة واحدة"),
            "Stated at https://example.invalid/terms, read 1 January 2027.")
```

The X rules in [docs/08-modules.md](08-modules.md) are not a list
to copy onto another network. A recommendation is not a floor unless you
choose the stricter reading, and you say so in the notes.

One reading for the choices a network page leaves open. A page that does
not state a number is not a setting. When two pages state two numbers, use
the smaller one and say so in the notes. Do not copy another network's
floors. A private API the platform names, with no window and no opt-in on
the pages you opened, is a private interaction kind and a send action that
is not public. Do not invent the window. Do not redeclare
`conversations.floor.private_opt_out`. `start_connect` and `finish_connect`
stay `NotWired` until the platform's own page states the parameters. A
password is not a setting. `fetch_new` stays `NotWired` until you have the
platform's poll call. `delete` is a public action when the audience can see
the removal. The SQL trigger clears the copy. The Python deletion method
raises `NotWired` until it is wired. The check proves the SQL. `options_on`
lists the module id, each public action that is not held, and the option
that gates each shared action the module binds. A table option
and a pure helper stay out. An option that is still a stub may be listed.
Applying the profile, examining it before the write, and the module check
each name that option in English and Arabic. The code is `option_not_wired`.
The notice is not a refusal. The capability is not in force until the option
is wired. A profile that turns a network on records the platform's terms in
both languages, with the date they were read and an `https://` page. The
check can see that the page is well formed and that a date is written. It
cannot prove the page is the platform's own. A person confirms that.

**When the platform's terms cannot be read** (the page refuses, or needs a
sign-in you do not have), say so in the profile's notice, in both languages,
set `terms_read = false` on that notice, hold every action that depends on them
(`HELD`), and do not publish the module. Never write them from memory.

**Quiet hours that hold.** A `HOLD` answer is not a refusal. The reply waits,
and `Decision.not_before` says when the quiet hours end. It is then decided
again and sent once, if everything still permits it; an approved reply keeps
its approval and uses up no attempt. The wait has the bound of a platform's
"not before" (`kernel.effects.MAX_DEFER_S`), counted from the first hold and
asked before every later attempt, whatever the decision then is; past it the
reply ends refused. Staff are told on every path that gives a held reply up.
A hold ends where the reply begins to wait for a person's approval: the time a
person takes is not counted, and a later hold starts a new bound. An approval
that runs out while its approved reply is waiting to be sent does not send it.
A refusal wins over a hold: quiet hours set to skip or to draft only, a
blackout and an active crisis refuse, whichever rule comes first. A rule of
one workspace applies to that workspace only. A night that runs past midnight
belongs to the weekday it began on. Crisis watch needs a person's approval,
and the approval of that person lets the reply go; a policy that needs no
person does not.

### Turning the module on

A profile shipped with the module turns on the module id and each public
action that is not held. A shared action you bind, such as
`conversations.reply`, is turned on by the option that gates it
(`conversations.approval.reply`). Add any option the module's path needs,
such as a local model: the sample lists `model.provider.ollama`. The modules it requires come on because the
manifest says so. Floors are not listed under `options_on`. Held ids are
not listed there either. A table option is not an action; leave it out.
The sample is
[templates/network/kazsocial_place_network/profiles/place.profile.toml](../templates/network/kazsocial_place_network/profiles/place.profile.toml).
A profile that turns a network on must set `governor.circuit.default` and
`governor.public_approval` in that file, and, when the module has a private
send action, `governor.private_approval`. The sample uses `open` and
`required`. The allowed circuit values are `open`, `allowlist` and
`closed`. The allowed approval values are `none` and `required`. The
circuit says who may use the agent:

- `open`: anyone who wrote, except a person on the blocklist. A circuit row
  may add a limit per person per day. It counts the person's messages that
  were allowed, each once however often its reply was tried.
- `allowlist`: only the people and person tags that a circuit row names.
  With no row it admits nobody.
- `closed`: the same, and a member of the organisation may also use it when
  the row allows members. A person who wrote on the network is not a member,
  so with no row it answers nobody who wrote. A member who asks for a reply
  is judged as that member when the approved reply is sent later, while they
  are still an active member.

A profile file cannot list people, so a new organisation that applies an
`allowlist` or `closed` profile could never answer. The module check refuses
such a profile when `ACTION_METHODS` binds an answer (`in_reply_to`,
`person` or `conversation`), and names `governor.circuit.default`. An
organisation that wants a smaller circle stores a `Circuit` with
`runtime.governor.save_circuit(ctx, circuit)`
(`kazsocial.modules.governor.ports`: `Circuit`, `CircuitId`, `CircuitMode`,
`UseKind`; one row for each connected account and each use), then sets the
mode. Saving again replaces every field of that row and returns the stored
row's id, which stays the first one. Adding a module never changes a circuit setting the organisation
already has. `governor.private_approval` is `none` or `required`. It is the
same rule for a private reply that `governor.public_approval` is for a public
one. When it is not set, a private send is refused. A flow may require approval
in addition; no flow removes it. A channel
profile does not set them: a channel sends cards under the organisation's
governor settings, which its network profile or the organisation itself
sets. A profile
that turns nothing on is refused. A monitored contact address is an input,
`place.contact.email`, declared with `value_type` `email`. `inputs` is a
top-level key. Do not put it under `[settings]`. The organisation
supplies it at install. The general token pattern stays `[A-Za-z0-9_.]+`.
An email is checked as an email, in Python and in SQL, and is not accepted
by widening that pattern.

A notice is a `[[notices]]` table with `en`, `ar`, an optional `source` and an
optional `terms_read`. `terms_read` is the day you read the platform's page
(`"2026-12-17"`), or `false` when you could not. Once an option of your adapter
is wired and can send, the module check refuses the profile
(`platform_terms_unread`) when a notice says `false`, or when a network profile,
or any profile that cites an `https://` page, records no day on any notice. The
check cannot prove the day is true.
`source` says where the rule was read: a page address or a document path. A
profile may carry several notices. A profile that turns a network on needs at
least one whose `en` and `ar` differ, each with the date the terms were
read written inside it, and whose `source` is the platform's `https://` page. A
document path is not enough for that one. The check names what each notice
lacks. This notice is complete:

```toml
[[notices]]
en = "The platform's developer terms were read on 17 December 2026."
ar = "قُرئت شروط المطورين للمنصة في 17 ديسمبر 2026."
source = "https://example.com/developer-terms"
terms_read = "2026-12-17"
```

`PROFILES` lives in `profiles.py`, next to `kinds.py`. Each item is a
`Declaration`: the id, and a title in English and Arabic. The id is the
file `profiles/<id>.toml`. That file's `title_en` and `title_ar` are the
declaration's title. The check loads the tuple and the files. A file that
is not in the tuple is refused. A tuple item with no file is refused. A
profile that turns a held id on, turns a floor off, names an unknown id,
or sets a number past the maximum in `settings.py` is refused the same
way as a built-in profile.

### The answers a builder needs

Each answer is the one reading the check accepts.

**Adding a module to an organisation that has a profile.** Call
`add_module` in `kazsocial.modules.profiles.services.profiles`:
`add_module(module_id, profiles, modules, registries, tenant_id, write, *,
query, profile_id=None, options_on=None, settings=None, supplied=None,
existing_modules=None, existing_options=None)`. `profiles` is
`load_registered(modules)`, and `registries` is
`registries_at_start(modules)`. `query(sql)` runs one statement and
returns its text: the service asks for
`kazsocial_tenant_settings_json(<tenant id>)::text` and
`kazsocial_tenant_option_choices_json(<tenant id>)::text`. `write(sql)`
receives the statement; running it is your step. `add_module` is synchronous:
both are plain functions, not `async`, and it calls `query(sql).strip()`. A
profile that declares `inputs` needs each of them in `supplied`, or the call
refuses. The network starter's profile asks for `place.contact.email` (your
copy's prefix in place of `place.`), which `add_place` below passes. With a
database, open a connection as its owner:

```python database
def add_one(
    owner: str, tenant_id: str, module_id: str, supplied: dict[str, object] | None = None,
) -> None:
    """Add a module to an organisation that has a profile, as the database's owner."""
    import json

    import psycopg

    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import add_module, load_registered

    modules = find_modules()
    with psycopg.connect(owner) as connection:  # one transaction for all of it

        def query(sql: str) -> str:
            value = connection.execute(sql).fetchone()[0]
            return value if isinstance(value, str) else json.dumps(value)

        add_module(
            module_id, load_registered(modules), modules, registries_at_start(modules),
            tenant_id, query, query=query, supplied=supplied,
        )


def add_place(owner: str, tenant_id: str) -> None:
    """The network starter's profile asks for one value, a contact address."""
    add_one(owner, tenant_id, "place.network", {"place.contact.email": "ops@example.com"})
```

Inside the runtime, an adapter reads and writes its own tables with
`database.read(ctx, work)` and `database.transaction(ctx, work)`, where `work`
takes the session. Both are asynchronous, so they are not what `add_module`
takes.

The example below fakes `query` with the profile's settings text because it
runs no SQL. A key the organisation
already set is not written again, including `governor.circuit.default` and
`governor.public_approval`. The example adds a module to an organisation
that already applied the Company profile:

```python runnable
def demo_add_module() -> None:
    """Add one module to an organisation that already has a profile."""
    import json

    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import add_module, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    written: list[str] = []

    def query(sql: str) -> str:
        """The organisation's settings and choices, as the database returns them."""
        if "kazsocial_tenant_option_choices_json" in sql:
            return "[]"
        return json.dumps([
            {"key": key, "value": value}
            for key, value in profiles["profiles.company"].settings
        ])

    resolved = add_module(
        "i18n", profiles, modules, registries,
        "00000000-0000-7000-8000-000000000010", written.append, query=query,
    )
    assert resolved.id
    assert "kazsocial_add_module" in written[0]
    assert "governor.public_approval" not in written[0]


if __name__ == "guide_example":
    demo_add_module()
```

`apply_profile` has the same shape:
`apply_profile(profile, profiles, modules, registries, tenant_id, write,
reset=False, supplied=None)`. `reset` replaces every module and option
choice. `supplied` fills the inputs the profile declares. After the addition,
the permit and the journal are the `outward_action` example above, and the
made-up mention fetched through a simulator is the walkthrough in section 4.

```python runnable
def demo_apply_profile() -> None:
    """Apply one profile to an organisation. The input it declares is supplied."""
    from kazsocial.kernel.loader import find_modules
    from kazsocial.kernel.registry import registries_at_start
    from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered

    modules = find_modules()
    registries = registries_at_start(modules)
    profiles = load_registered(modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.government"], profiles, modules, registries,
        "00000000-0000-7000-8000-000000000010", written.append,
        supplied={"privacy.residency.region": "sa"},
    )
    assert "kazsocial_apply_profile" in written[0]


if __name__ == "guide_example":
    demo_apply_profile()
```

**Empty arguments.** The check calls each pure method with empty values:
`body` is `b""`, `headers` and `query` are `{}`, `secret` is `""`, and every
other argument is `None`. It calls every other port method with realistic
values, of the port's own types where the port has one, and a recording HTTP
client under the config key `http`. A stub raises `NotWired` in both cases,
before it uses the client. A wired method answers; it never raises
`NotWired`, and a pure method never raises it at all.

**A network marked wired as a whole.** When the adapter's own option is
`WIRED`, a method your platform has no call for may stay `self._not_wired()`,
with no stub option of its own. The check refuses that when the method has an
option of its own, when `ACTION_METHODS` binds it, and for `fetch_new` unless
the intake is `webhook`. A method left out refuses at run time; it is never
counted as done.

**The option id on `NotWired`.** It is the adapter class's `option_id`, not
the id of the method's own option. `self._not_wired()` does this. The
method's option may still exist, for its status.

**`accept_challenge` and `receive`.** Both are pure. With no handshake,
`accept_challenge` returns `None`. When there is nothing to read, `receive`
returns `()`. They do not raise `NotWired`, and they do not claim a webhook
was verified.

**The webhook header.** The network starter reads `x-place-secret`, the
sample name; the copy leaves a hyphenated token alone (below), so rename it
to the platform's header. It returns false when the header is absent, empty,
blank, or present but unproved: a stub has no signature check, so it accepts
nothing. When the platform has no inbound webhook, keep that refusal and do
not invent a header. The channel starter receives the resolved secret as its
`secret` argument and reads no header.

**The result types.** `fetch_new` returns
`FetchResult(interactions, cursor=None)`. `publish`, `reply`, `send_private`,
`delete` and `reconcile` return
`EffectResult(outcome, effect_id, external_id=None, detail="")`. `outcome` is
`Outcome.DONE`, `Outcome.REFUSED` or `Outcome.UNKNOWN`: a floor refusal is
`REFUSED`, and a timeout after the request left is `UNKNOWN`, never a second
request. They are in `kazsocial.modules.conversations.ports` and
`kazsocial.kernel.effects`. Do not define your own result type; the check
refuses it.

**What a `DONE` send owes.** Return in `external_id` the id the platform gave
every public post and reply, and keep returning it from `reconcile`. A request
to stop that answers a post is matched by that id. When a post went out with no
id, KazSocial cannot tell which public "stop" answers it, so from then on every
public reply that says stop to a post it does not know, on that account, opts
its writer out. A network that never gives ids holds nobody's replies for this:
only the people who wrote the word are opted out.

```python runnable
def demo_results() -> None:
    """fetch_new returns FetchResult. An action returns EffectResult."""
    from uuid import uuid4

    from kazsocial.kernel.effects import EffectResult, Outcome
    from kazsocial.modules.conversations.ports import FetchResult

    page = FetchResult(interactions=())
    assert page.cursor is None
    refused = EffectResult(outcome=Outcome.REFUSED, effect_id=uuid4())
    assert refused.external_id is None
    unknown = EffectResult(outcome=Outcome.UNKNOWN, effect_id=uuid4(), detail="timed out")
    assert unknown.outcome is Outcome.UNKNOWN


if __name__ == "guide_example":
    demo_results()
```

**The idempotency key.** A send's `content.extras["effect_id"]` is the id of its
row in the effect journal. Give it to the platform as the idempotency key when
the platform takes one. It is the same on every attempt of one send, and
another send has another. Return it as the `effect_id` of your `EffectResult`.

**Where a floor or a method reads a stored setting.** Not from `Context`: a
context carries the tenant, the workspace, the actor, the locale, the trace
and the permissions, and no settings. With a database, `build_runtime` (and
`build_registry`) puts a `SettingReader` in each adapter's
`config["settings"]`, scoped to that adapter's module:

`async def value(self, ctx: Context, setting_id: str) -> SettingValue`

It answers what applies to the organisation in `ctx`: the stored value, or the
declaration's `default` when nothing is stored, or `None` when it declares no
default. Every call reads storage, so a change is seen by the next call. It
raises `SettingRefused` (a `RefusedBeforeEffect`) for an id that is not
declared or that your module may not read, for a stored value outside the
declared bounds or type, and for a read that failed. Do not catch it and use a
default. A failed read carries the reason `setting_unreadable`: let it leave your
method, a send included, because the runtime keeps the work and tries again. Any
other reason is a refusal that ends the work. A method of yours whose own read
fails raises too; it never answers no. No reader in the config means nothing was
read: refuse. Your module
reads its own settings, and one another module declares with `shared=True` when
your manifest requires that module. After the profile is applied, a member who holds
`settings.manage` changes one of them with `profiles.settings.change`: a value
outside your declaration, or looser than the profile sets, is refused. A value with no declared type and no bound
is a token, `[A-Za-z0-9_.]+`, so it holds no spaces. `check`, the floor
method, may await this reader, and may read what your own tables and the store
already hold; it calls no outside service.

A limit the organisation may lower is a setting with the platform's number as
its `maximum` and its `default`. The starter declares `place.reply.max_chars`
and enforces it before it sends:

```python runnable
def demo_setting_limit() -> None:
    """Read the organisation's limit through the port, and refuse past it.

    ``build_runtime`` puts the reader in ``config["settings"]``. This block
    stands in for it: one organisation stored 20, and 500 is the default.
    """
    import asyncio
    from uuid import uuid4

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.errors import RefusedBeforeEffect
    from kazsocial.kernel.ids import TenantId

    def organisation() -> Context:
        return Context(
            tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()),
            trace_id="limit",
        )

    stricter, other = organisation(), organisation()

    class Stored:
        """The runtime passes the real reader instead."""

        async def value(self, ctx, setting_id):
            assert setting_id == "place.reply.max_chars"
            return 20 if ctx.tenant_id == stricter.tenant_id else 500

    settings = Stored()

    async def reply(ctx, text: str) -> str:
        limit = await settings.value(ctx, "place.reply.max_chars")
        if len(text) > limit:
            raise RefusedBeforeEffect("Too long. أطول من الحد.", reason="reply_too_long")
        return "send it"

    assert asyncio.run(settings.value(stricter, "place.reply.max_chars")) == 20
    assert asyncio.run(reply(other, "x" * 21)) == "send it"  # nothing stored: 500
    try:
        asyncio.run(reply(stricter, "x" * 21))
    except RefusedBeforeEffect as exc:
        assert exc.reason == "reply_too_long"
    else:
        raise AssertionError("past the organisation's limit")


if __name__ == "guide_example":
    demo_setting_limit()
```

The module check has no runtime behind it. It puts a stand-in
reader in `config["settings"]`. The reader answers each declared `default`
(its `maximum` when it declares no default, as a profile would set it),
and the check calls the wired methods again with the strictest value of
each bounded setting (its `minimum`, or its `maximum` when it has no
minimum). At the strictest value a method may refuse, by returning
`Outcome.REFUSED` or raising `RefusedBeforeEffect`, and only before it has
written to the platform. `settings` is reserved: the check gives its own
reader, over your `for_check` database too, and ignores a `settings` key of
yours. `for_check` may still supply other keys, such as a simulator.

The check also runs your intake, and a wired one has to finish: it names the
account and network it was asked about and a declared interaction kind, and
it raises nothing. It then calls each bound action with permits that do not
cover the call. No request may leave before the permit is checked, whatever
the method returns afterwards. A wired method that is not pure returns what its
port says, whatever your own return annotation says; an annotation that cannot
be tested, such as `Any`, is not judged, and a pure method is checked only for
what this guide says of it. A wired poll or webhook intake that raises
`NotWired`, `CredentialsRefused` or `ConsentWithdrawn` against the check's
stand-ins is a failure. The signed webhook has to be stored and then answered
with a success status. A held connection is played from
`fixtures.STREAM`. A module that never answers,
such as a `message_arrives` that never returns, hangs the check: stop it
yourself.

**What the check does not prove.** It does not prove that one send leaves once,
that your adapter looks at the permit again after a wait, that two database
writes at once are safe (a copy and its deletion), or who a message is for when
your signed fixture does not say. A clean check is not evidence of any of
these. A person other than the author reviews them.

**`for_check`.** An optional `@classmethod` on the adapter that returns a
dict of the config keys only your module needs, such as
`{"place.simulator": PlaceSimulator()}`. The check already supplies `http` (a
client that opens no socket and answers status 200), `base_url`
(`http://127.0.0.1`), `allow_private` (true), `now` (1700000000),
`timeout_s` (10.0) and `settings` (the stand-in reader). It never replaces
those with yours, with one exception: an `http` from your `for_check`, such
as your simulator, takes the client's place, and its requests are counted the
same way: its `request` is an async method, and all you send goes through it.
On an object that takes no new attribute (`__slots__`), call nothing but
`request`: the check cannot see what another method sends, so it refuses to
certify the adapter (`stand_in_unobserved`). When it runs your methods the check uses your module's
`for_check` keys and no other module's; start your keys with your module's
prefix. It counts the requests made through them too. `build_runtime` does not call `for_check`: at run time your adapter's
own keys come from `module_config`, and the runtime services you declare
come from `runtime_needs` (the supported composition, below).

**The first poll, proved.** For a polling network with a wired `fetch_new`,
let `for_check` also return `message_arrives`, a function of your simulator:

```text
def message_arrives(external_account_id: str) -> str:
    """One new message arrives for this account. Returns its external_id."""
```

The check polls with no cursor, keeps exactly the cursor you returned, calls
`message_arrives` and polls again: that message must come. Then it polls once
with nothing new, calls it again and polls: the second must come too. Only
what that poll itself stored counts, so give each message its own id: when both
have one id, the check says the second is not proved. Without
`message_arrives` the check says that this was not proved, and does not refuse
the module.

**What the check lends.** A network or channel adapter needs no code for the
check. Each key your `for_check` does not supply is stood in:

- `database`: stores nothing. A statement on a table named in `fixtures.ROWS`
  finds that row; any other finds nothing. Declare every column your statement
  asks for: a row that lacks one is not found, as no real row lacks one.
  `execute` counts one row for a declared table and none for another;
  `execute_many` counts each of its rows the same way.
- `connection`: a channel method gets a whole `ChannelConnection` of your
  option. `secret_refs` holds `bot_token` and `webhook_secret`, which resolve in
  the stand-in vault. Name any other reference or setting in `fixtures.py`, as
  `CONNECTION = {"secret_refs": ["app_token"], "settings": {"team": "made-up"}}`.
- `secrets`: every reference resolves to one made-up value. `put`, `rotate`,
  `delete`, `destroy_version`, `seal_value` and `open_value` work too, so a
  token renewal runs; a value put or rotated is what resolves afterwards.
- `store`, `journal`, `flows`, `objects`: only the calls your `runtime_needs`
  declares.
  `get_account`, `get_interaction` and `get_person` answer whole records of
  their port types, on your network.
- `http`: status 200. One `HTTP_ANSWER` answers every request the module
  makes, whatever its method and path, so put in that one body every field any
  of them reads. Declare it in `fixtures.py`:

```python
ROWS = {"place_tokens": {"token_ref": "00000000-0000-7000-8000-0000000000aa"}}
HTTP_ANSWER = {"status": 200, "body": {"messages": [{"id": "made-up"}]}, "headers": {}}
```

A simulator that answers only for ids it knows must know the ids the check
sends: the account is `harbour-account` (handle `harbour`), a person
`person-harbour`, a conversation `thread-harbour`, a post `post-0` or `post-1`,
and any other text argument is its own name followed by `-harbour`, for
example `in_reply_to_external_id-harbour`. A platform that accepts only an
address of its own shape declares one made-up address as `fixtures.ADDRESS`:
the check sends to it instead of `person-harbour` or `thread-harbour`, and
sends from the account `SIGNED_WEBHOOK` names when that fixture names one.

**When the requests need different answers,** such as a read before a send,
give the check your own client: `for_check` returns it under `http`. The
network starter has one in `simulator.py`:

```python runnable
class PlaceAnswers:
    """An HTTP client with its own answer for each request, for ``for_check`` and tests.

    ``answers`` maps (method, path) to a JSON body. A request with no answer
    gets 404. It opens no socket.
    """

    def __init__(self, answers: dict[tuple[str, str], object]) -> None:
        self.answers = answers

    async def request(self, ctx: object, request: object) -> object:
        import json
        from urllib.parse import urlsplit

        from kazsocial.modules.security.ports import OutboundResponse

        del ctx
        asked = (request.method, urlsplit(request.url).path)  # type: ignore[attr-defined]
        found = self.answers.get(asked)
        return OutboundResponse(
            status=404 if found is None else 200, headers={},
            body=json.dumps(found).encode("utf-8"),
        )


def demo_answers_by_request() -> None:
    """A read and a send get different answers."""
    import asyncio

    from kazsocial.modules.security.ports import OutboundRequest

    client = PlaceAnswers({
        ("GET", "/rooms/r1/members"): {"member": True},
        ("PUT", "/rooms/r1/send"): {"id": "made-up-1"},
    })

    async def run() -> None:
        read = await client.request(None, OutboundRequest(
            method="GET", url="https://example.invalid/rooms/r1/members"))
        sent = await client.request(None, OutboundRequest(
            method="PUT", url="https://example.invalid/rooms/r1/send", body=b"{}"))
        missing = await client.request(None, OutboundRequest(
            method="GET", url="https://example.invalid/other"))
        assert read.body == b'{"member": true}'
        assert sent.body == b'{"id": "made-up-1"}'
        assert missing.status == 404

    asyncio.run(run())


if __name__ == "guide_example":
    demo_answers_by_request()
```

```python
@classmethod
def for_check(cls):
    return {"http": PlaceAnswers({
        ("GET", "/rooms/r1/members"): {"member": True},
        ("PUT", "/rooms/r1/send"): {"id": "made-up"},
    })}
```

Copy the class into your adapter's package or keep `simulator.py`. When a call
does not complete, the check names the method, whose client answered (its
stand-in, or your `for_check` client), each request's method and path, and the
refusal's code and detail.

A port of your own is not lent: supply it from `for_check`.

**The access token's reference.** A connected account holds no token; the
network keeps tokens in the vault. Your module's own table, keyed by the
account, holds the `secret://<uuid>` reference. The adapter is built with the
config mapping: the `SecretStorePort` under the key the composition uses
(`secrets` in the runtime proof) and the `HttpClientPort` under `http`. Your own
table is read through the `DatabasePort` under the key `database`. Parse
the reference, `await store.resolve(ctx, ref)`, then call `reveal` on the
value. Send the string only in the header. Where a platform takes the token in
the URL path, know what is masked: the pinned client masks a path segment that
begins `/bot` (`/bot<token>`), one of 16 characters or more that holds a digit,
and any of 32 or more. It drops the query and any user info from the URLs it
logs. A shorter token in a path is logged as it is. Do not publish a module that
would put one there.

**A value of one account that is not a secret,** such as the address of its
server. KazSocial has no per-account settings: a setting is for the whole
organisation, `module_config` for the whole installation, and a free text
column in your table counts as content that a deletion must clear. Put the
value in the vault and keep the reference, as for the token. A value from a
fixed list may be a column with a CHECK of literals.

```python runnable
def demo_account_value() -> None:
    """One account's own value that is not a secret, such as its server's address.

    It goes in the vault. Your table keeps the reference, keyed by the account.
    """
    import asyncio
    from uuid import uuid4

    from kazsocial.modules.security.ports import SecretRef, SecretRefId, SecretValue

    class Vault:
        """Stands in for ``config["secrets"]``: the same two calls."""

        def __init__(self) -> None:
            self.held: dict[object, SecretValue] = {}

        async def put(self, ctx, name, value, *, purpose):
            ref = SecretRef(SecretRefId(uuid4()))
            self.held[ref.id] = value
            return ref

        async def resolve(self, ctx, ref):
            return self.held[ref.id]

    async def run() -> None:
        secrets, account_id = Vault(), uuid4()
        ref = await secrets.put(
            None, f"place-server-{account_id}",
            SecretValue("https://example.invalid"), purpose="network")
        stored = ref.uri()  # this string goes in your table
        assert stored.startswith("secret://")
        value = await secrets.resolve(None, ref)
        assert value.reveal() == "https://example.invalid"

    asyncio.run(run())


if __name__ == "guide_example":
    demo_account_value()
```

Three names look alike. `store.resolve(ctx, ref)` is the only way an adapter
reads a secret; the store has no `reveal`. `value.reveal()` is a method of the
`SecretValue` that `resolve` returns. `reveal_connection(ref)` is not part of
the secret store: it belongs to the small object the database adapter reads
its own connection string from, before there is a database to hold a vault.
An adapter never calls it.

**SQL from your adapter.** Run it through the `DatabasePort` in
`config["database"]`. The session is scoped to the organisation in `ctx`.
Parameters are `%s`, never text joined into the statement, and a row is a
`dict` by column name:

```python
async def work(session):
    row = await session.fetch_one(
        "select token_ref from place_tokens where account_id = %s", (account_id,))
    return None if row is None else row["token_ref"]

found = await self.config["database"].transaction(ctx, work)
```

A session also has `fetch_all` and `execute`, which returns the row count.

**What `HttpClientPort.request` returns.** `OutboundResponse`: `status` (an
int), `headers`, `body` (bytes), `peer_ip` and `elapsed_ms`. Read the
`x-ratelimit-*` headers from it. A timeout raises `ConfigError`; catch it and
return `Outcome.UNKNOWN`, never a retry.

**A `ConfigError` is not a refusal.** An exception from a send other than
`RefusedBeforeEffect` is recorded as `unknown`, and nothing retries it blindly.
When you know nothing left the machine (a missing token, a value you cannot
build a request from), raise `RefusedBeforeEffect` with a message and a `reason`.

```python runnable
def demo_response() -> None:
    """HttpClientPort.request returns OutboundResponse."""
    from kazsocial.modules.security.ports import OutboundResponse

    response = OutboundResponse(
        status=200, headers={"x-ratelimit-remaining": "9"}, body=b"{}",
    )
    assert response.status == 200
    assert response.headers["x-ratelimit-remaining"] == "9"
    assert response.body == b"{}"


if __name__ == "guide_example":
    demo_response()
```

**`FloorVerdict.reason`.** It is a `Bilingual` or `None`. A refusal may name
its floor in both languages. An allowance may leave it `None`. KazSocial does not
keep these words, about a private or a public message: they may quote it. The
floor's declared title is stored and told instead, and staff are told the
floor's id. So write what a person should read in the floor's title.

```python runnable
def demo_reason() -> None:
    """FloorVerdict.reason is a Bilingual or None."""
    from kazsocial.kernel.i18n import Bilingual
    from kazsocial.modules.conversations.ports import FloorVerdict

    silent = FloorVerdict("place.floor.one_rule", True)
    assert silent.reason is None
    refused = FloorVerdict(
        "place.floor.one_rule", False, Bilingual("Not allowed.", "غير مسموح."),
    )
    assert refused.reason is not None
    assert refused.reason.ar == "غير مسموح."


if __name__ == "guide_example":
    demo_reason()
```

**`options_on` for a wired option that is not a public action.**
`options_on` turns on what may run. List the module id, each public action
that is not held, and, for a shared action you bind, the option that gates it
(`conversations.approval.reply`). An action left out is refused at send time.
If your module sends privately, also list the option that gates that action
(`conversations.approval.send_private` for the shared action; `send_private`
is not a public action). `fetch_new` is not an action: leave it out. A table
option and a pure helper stay out too. A staff channel lists its channel id
and its public actions, and no table option.

The check and `apply_profile` may answer that
`conversations.approval.reply` (or `.publish`) "is not wired yet. Turning it on
does not put it in force". That is about the option itself: whether a public
reply waits for a person is `governor.public_approval`. Keep the id in
`options_on`, because it is what lets the shared action be sent.

**`start_connect` and `finish_connect`.** "Until" is a gate, not a ban. Keep
both `NotWired` before the platform's page is read; once it states the
parameters, wire them with those parameters. A password is never a setting.

**Saving an account or a person again.** `save_account` connects a stored
account again, or replaces its stored webhook secret reference, only when its
`connected_at` is later than the stored one. Set it to now when you connect
again or change a secret. `upsert_person` never lifts `never_reply` or a
restriction, and a save with an older `last_seen` does not rename the person.
A connection closed by withdrawn consent is never saved again: connect with a
new id.

**How the screens draw your platform.** Declare `CONNECT` on your adapter and
the staff screen shows the platform by itself: its title is your module's
`title_en` and `title_ar`. Without it the screen offers no way to connect.

```python
CONNECT = ConnectForm(
    sign_in=False,  # True: start_connect and finish_connect work
    keys=(
        ConnectField("external_id", Bilingual("Box number", "رقم الصندوق")),
        ConnectField("token", Bilingual("Token", "الرمز"), secret=True),
    ),
)
```

`keys` names what `connect_with_keys` reads. A field marked `secret` is typed as
a password; you put it in the vault. Do not ask for `verify_token`: the core
adds it.

**A platform with no sign-in page** (a token from its console, a bot
password). Leave `start_connect` and `finish_connect` unwired and wire
`connect_with_keys` and `renew_token`. They are not abstract, so the generated
method table in section 5 does not list them. In `connect_with_keys`, ask the
platform that the values are good, put each secret in the vault
(`SecretStorePort.put`), save with `save_account` and return the account; on any
failure keep nothing. The core calls it from `AccountConnectService`
(`kazsocial.modules.conversations.services.accounts`), which checks the
member's right and writes the audit line:

```text
AccountConnectService(runtime.registry, runtime.store, runtime.host.open_webhook)
    .connect_with_keys(ctx, network_id, workspace_id, keys)
```

- Name the platform's account id `keys["external_id"]`: the core refuses one
  that is connected already.
- The core adds `keys["verify_token"]`, a word it made. A platform that asks for
  one is shown it once; save it as `webhook_challenge_ref`.
- For `INTAKE = "webhook"` the core then opens the webhook address, and calls
  your `disconnect` if it cannot. So wire `disconnect` too.
- `renew(ctx, account_id, token=...)` of the same service calls `renew_token`.

The web application builds it and serves it
(`POST networks/{network_id}/accounts/keys` and the others); `build_runtime`
alone does not. Its `webhook_address` is the key: the address to give the
platform is `<public address>/v1/hooks/x/<key>`.
[examples/line](../examples/line) shows the other
half, a table of your own for the token's reference (never the token), read at
each send: `save_token_ref` in
[its adapter](../examples/line/kazsocial_line_network/adapters/network.py).

**`send_private` and a direct mention.** `conversation_external_id` is the
external id of the stored conversation (thread): the
`ReceivedInteraction.conversation_external_id` you reported at intake. It is
not the parent status id and not `in_reply_to_id`. Report the platform's
thread id (a conversation, a chat) in that field. With the binding role
`conversation` the runtime passes that stored id; with `person` it passes the
person's external user id instead. Bind the role your adapter addresses.

**The flow that answers a private message.** `flows.answer` sends
`conversations.reply`, which is public: on a private interaction its run is
refused (`flows.visibility`). `flows.send_private` is the `action_id` that
sends `conversations.send_private`. The first flow that matches an
interaction is the one that runs, so give each flow an `interaction_kind`:

```python
from kazsocial.kernel.ids import new_id
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus

flow = Flow(
    id=FlowId(new_id()), name="Answer private messages", status=FlowStatus.ACTIVE,
    trigger_id="flows.interaction", action_id="flows.send_private",
    approval=FlowApproval.AUTOMATIC, network_id="place.network",
    interaction_kind="place.private_note",
)
```

`AUTOMATIC` adds no rule of the flow's own: `governor.private_approval` still
decides, and the starter's profile sets it to `required`. `FlowApproval.POLICY`
names one approval policy: an active flow with it and no `approval_policy_id`
is refused.

`place.private_note` is the private kind the network starter declares, and the
starter does not send privately yet. Add
`("conversations.send_private", "send_private", "conversation")` to
`ACTION_METHODS`, write and wire `send_private`, declare
`private_messages=True` in `capabilities`, and put
`conversations.approval.send_private` in your profile's `options_on`.
[examples/line](../examples/line) is a complete private sender.

**Where the words of a private message are.** In
`conv_interactions.text`; keep no copy in a table of yours. Without a consent
record KazSocial empties that column when the intake work on the message ends,
a reply still waiting for approval included, and no later than
`text_expires_at`. So `''` there afterwards is expected. To prove that a
deletion clears the words, take the message in and do not start the worker:
read the text, report the deletion (`EventEffect.DELETES`), then read `''`,
with the row in `conv_network_deletions`.

Before a private send, the runtime checks, and refuses on the first failure:

- the module, the action's option, the account and the connection are on;
- the interaction's account is the one the permit names, and the person is
  the interaction's author;
- the draft answers that interaction, and its conversation is the
  interaction's thread;
- the thread belongs to this account and external id;
- the person has not opted out and is not restricted;
- the reply window: a closed or unknown window refuses a free-form send, and
  only a template approved for this account passes a closed one. A network
  whose `reply_window` capability is an explicit `False` has no window unless
  the account is `timed`;
- the network adapter's `check` still grants.

Which of these needs a thread depends on the binding role. With `conversation`,
a missing thread is refused before a permit, and writes no journal row. With
`person`, none is needed: the runtime passes the person's external user id, so
a platform that addresses people needs no made-up conversation. The reply window
is a separate requirement under both roles. A free-form send passes only when the
account's window is `none`, or is `timed` and the thread's
`reply_window_ends_at` is still ahead. With no thread there is no end time, so a
`timed` window refuses; an `unknown` one always does.

**The simulator and 127.0.0.1.** The simulator stays in the process and opens
no socket. "On 127.0.0.1" means an `OutboundRequest` whose URL names that
host (with `allow_private=True`, as the sample does), or the Postgres the
check starts there. It does not mean your adapter listens. A test may run a
listener on 127.0.0.1; the adapter and the simulator do not bind.

**The sample header and the copy command.** The copy replaces whole sample
tokens: `PlacePort`, every class name that holds `Place`, `place_`, `place.`, and the
bare word `place` in a host or a path. A longer word that only contains the
sample, such as `replace_all` or `workplace.`, stays. A hyphenated token such as
`x-place-secret` is not a sample name and stays. Rename that header to the
platform's own header, or remove it when the platform has none. Do not keep
a sample name the platform does not use.

### What a message answers, and the automation notice

A network whose public messages hang under something also implements
`AnsweredWordsPort.answered(ctx, account_id, external_id)`: the post's words, a
video's title, the parent comment, at most four, outermost first. It is read when
a draft is made, fenced as outside text and never stored. Our own post is taken
from the record first. Instagram implements it; Messenger and WhatsApp carry
private messages only, so the record already holds the exchange. A network that
asks an automated reply to say so sets `asks_disclosure = True`; the agent then
adds the persona's notice after the model.

## 4. Testing

From the environment where your package is installed:

```text
python -m kazsocial.testing river.network
```

Omit the id to check every installed plugin module. The command loads the
entry point beside the built-in modules, runs
[src/kazsocial/testing/network.py](../src/kazsocial/testing/network.py) or
[src/kazsocial/testing/channel.py](../src/kazsocial/testing/channel.py), applies
migrations on a new Postgres that listens on 127.0.0.1, and reads each of
your tables as a role that is not a superuser. Docker must be able to run
`pgvector/pgvector:pg18`. The container name starts with
`kazsocial-module-check-` and a new id. The check removes only the container
that run created. No live network is called.

The command prints each step it finished, in English and Arabic: the
module loaded, migrations applied on `kazsocial-module-check`, row security
checked as a non-superuser, the deletion behaviour proved (a network
module only), and profiles validated. It does not print a step it
skipped. If Docker is stopped, it prints one sentence in English and
Arabic, does not report the module as faulty, does not print
`No problems`, and exits with code 3: the module was not checked. If the image is missing, it exits non-zero and prints
that problem in both languages. It does not print `No problems` for
that run.

When every step that applies has finished and nothing was refused, the
last line is `No problems. لا مشكلات.`

A problem is four lines: `problem`, `المشكلة`, `what to do`, `ماذا تفعل`.
The English line is the check's own text and names the id or the table.
The others say what is wrong and what to change. The usual ones:

| What the English line contains | What to do |
|---|---|
| `no floors` | A network adds `FLOORS` in `kinds.py`. A staff channel declares none. |
| `no network id` | A network adds `NETWORKS` in `kinds.py`. A staff channel declares none. |
| `not under its prefixes` | Start the id with your prefix. |
| `does not fire on kind` | Listen for `kind` and `lifted_at`. |
| `is not an interaction kind` | Declare the private kind in `INTERACTION_KINDS`. |
| `returned instead of raising NotWired` | Raise `NotWired` from a method that would call the platform. |
| `did not return a FloorVerdict` | `check` returns one `FloorVerdict` per id in `FLOORS`. `floors` returns `NetworkFloor`. |
| `did not return NetworkCapabilities` | Return `NetworkCapabilities` from `capabilities`. |
| `intake must be` | Set `INTAKE` in `kinds.py` to `polling`, `stream`, or `webhook`. |
| `POLL_INTERVAL_S is not` | Make `POLL_INTERVAL_S` a number of seconds from 0 to 86400, or leave it out. |
| `private kind uuid` | Use a new uuid. The copy command generates one. |
| `wrong port signature` | Use the port's parameter names. |
| `no 'tenant_id uuid not null'` | Add that column. |
| `row level security not forced` | Force row-level security. |
| `a row was visible to another organisation` | The policy must filter on the setting kazsocial.tenant_id. |
| `implements NetworkPort` | A staff channel implements `ChannelPort` only. |

Your own tests live next to the package, not inside it, so the check does
not import them. The starter's tests are
`templates/network/tests/test_module.py` and
`templates/channel/tests/test_module.py`, with
`test_simulator.py` beside each for the simulator. They do not open a
socket.

### From the starter to a working path

The check proves the module's shape. A path that runs also needs the runtime
to find your adapter, and a binding for the action it dispatches.

- A method is wired per method as well as per class. The adapter option in
  `options.py` has `Status.WIRED`. A method option anchored at
  `py:<module>:<Class>.<method>` wins over the class option, so one method
  can be wired while the rest are stubs.
- `ACTION_METHODS` in `kinds.py` is `(action id, port method, role)`. The
  role is one of `in_reply_to`, `person`, `conversation`, `new`, `external`,
  and it says which argument the runtime passes. A missing binding is a
  refusal before a journal row or a publication exists.
- A shared action id, such as `conversations.reply`, is dispatched by every
  network that binds it. The module's own id, such as `place.publish`, is
  bound by that module. The starter also declares its reply as a flow
  action, so a flow may name `place.reply`; its test runs that route with a
  simulated delivery.
- `build_registry(modules, registries, config)` constructs every installed
  adapter with that config: the database, the vault, the HTTP client, and
  whatever your adapter needs, such as a simulator. The host then calls
  `registry.network(<network id>)` and `registry.binding(...)`.

Mark the option in `options.py`; a new option is a stub:

```python
from kazsocial.kernel.options import Option, Status

Option("place.reply", "place.network", B("Reply", "رد"),
       "py:kazsocial_place_network.adapters.network:PlaceNetwork.reply",
       action="place.reply", status=Status.WIRED)
```

The network walkthrough wires `fetch_new` to the simulator and polls through
`Host`: the adapter resolves the platform account id, and the cursor advances.

```python runnable
def demo_walkthrough() -> None:
    """Wire fetch_new, poll through Host, and keep each event's id stable."""
    import asyncio
    from datetime import datetime, timezone
    from uuid import uuid4

    from kazsocial.kernel.context import Actor, ActorKind, Context
    from kazsocial.kernel.ids import TenantId, WorkspaceId
    from kazsocial.kernel.registry import Registries, Registered, RegistryKind, registries_at_start
    from kazsocial.modules.conversations.ports import (
        AccountStatus, ConnectedAccount, ConnectedAccountId, FetchResult, IntakeBatch,
        NetworkId, ReceivedInteraction, Visibility,
    )
    from kazsocial.modules.runtime.services.host import Host
    from kazsocial.modules.runtime.services.registry import AdapterRegistry
    from kazsocial_place_network.adapters.network import PlaceNetwork
    from kazsocial_place_network.simulator import PlaceSimulator

    class AlwaysOpen:
        """The organisation has the module and its network option on."""

        async def transaction(self, ctx, work):
            del ctx

            class Session:
                async def fetch_value(self, sql, args=()):
                    del sql, args
                    return True

            return await work(Session())

    class StoredConversations:
        """The few store answers one poll needs, and the batch it stored."""

        config = {"database": AlwaysOpen()}

        def __init__(self, account, registries) -> None:
            self.account = account
            self.registries = registries
            self.saved = None
            self.kept = ()

        async def get_account(self, ctx, account_id):
            del ctx
            assert account_id == self.account.id
            return self.account

        async def intake_cursor(self, ctx, account_id, stream):
            del ctx, account_id, stream
            return self.saved

        async def advance_intake(self, ctx, cursor, interactions, *, people=(), conversations=()):
            del ctx, people, conversations
            self.saved = cursor
            self.kept = interactions
            return IntakeBatch(
                cursor=cursor, interaction_ids=tuple(item.id for item in interactions),
            )

    class SimulatedPlaceNetwork(PlaceNetwork):
        """The starter with one capability wired: fetching new interactions."""

        async def fetch_new(self, ctx, account_id, cursor):
            # account_id is KazSocial's internal id. The platform wants its own.
            account = await self.config["accounts"].get_account(ctx, account_id)
            start = 0 if cursor is None else int(cursor)
            events = self.config["simulator"].fetch()
            return FetchResult(
                interactions=tuple(
                    ReceivedInteraction(
                        network=NetworkId("place.network"),
                        external_account_id=account.external_id,
                        kind="conversations.mention",
                        external_id=f"made-up-{start + index}",
                        external_user_id="made-up-user",
                        occurred_at=datetime.now(timezone.utc),
                        visibility=Visibility.PUBLIC,
                        text=text,
                    )
                    for index, text in enumerate(events)
                ),
                cursor=str(start + len(events)),
            )

    base = registries_at_start()
    extra = () if "place.network" in base.ids(RegistryKind.OPTIONS) else (
        Registered(RegistryKind.OPTIONS, "place.network", "kazsocial_place_network", None),
    )
    registries = Registries(base.entries + extra)
    account = ConnectedAccount(
        id=ConnectedAccountId(uuid4()), workspace_id=WorkspaceId(uuid4()),
        network=NetworkId("place.network"), external_id="12345", handle="made-up",
        status=AccountStatus.CONNECTED, connected_at=datetime.now(timezone.utc),
    )
    assert str(account.id) != account.external_id  # the internal id is not the platform's
    store = StoredConversations(account, registries)
    sim = PlaceSimulator()
    sim.inject("hello")
    adapter = SimulatedPlaceNetwork({"simulator": sim, "accounts": store})
    registry = AdapterRegistry(
        {"place.network": adapter}, {}, {}, {"place.network": "polling"},
    )
    ctx = Context(
        tenant_id=TenantId(uuid4()), actor=Actor(ActorKind.SYSTEM, uuid4()),
        trace_id="walkthrough",
    )
    host = Host(registry, store, None)
    assert asyncio.run(host.poll(ctx, account.id)) == 0
    assert [item.external_id for item in store.kept] == ["made-up-0"]
    assert store.saved.cursor == "1"
    sim.inject("again")
    assert asyncio.run(host.poll(ctx, account.id)) == 0
    assert [item.external_id for item in store.kept] == ["made-up-1"]
    assert store.saved.cursor == "2"

```

The channel walkthrough wires `send_card`:

```python runnable
def demo_walkthrough() -> None:
    """Wire one capability, build the registry, and send a card through it."""
    import asyncio

    from kazsocial.modules.channels.ports import Button, OutgoingCard, SentMessage
    from kazsocial.modules.runtime.services.registry import AdapterRegistry
    from kazsocial_desk_channel.adapters.channel import DeskChannel
    from kazsocial_desk_channel.simulator import DeskChannelSimulator

    class SimulatedDeskChannel(DeskChannel):
        """The starter with one capability wired: sending a card."""

        async def send_card(self, ctx, connection, chat_id, card):
            del ctx, connection
            sim = self.config["simulator"]
            sim.send_card(card.body, "made-up-draft", "1", tuple(b.label for b in card.buttons))
            return SentMessage(external_id=f"made-up-{len(sim.cards)}", chat_id=chat_id)

    sim = DeskChannelSimulator()
    adapter = SimulatedDeskChannel({"simulator": sim})
    registry = AdapterRegistry({}, {"desk.channel": adapter}, {}, {})
    card = OutgoingCard(
        title="Approve", body="hello", buttons=(Button("Approve", "approve:1"),),
    )
    sent = asyncio.run(
        registry.channel("desk.channel").send_card(None, object(), "chat", card)
    )
    assert sent.chat_id == "chat"
    assert sim.cards[0]["buttons"] == ("Approve",)

```

## 5. A staff channel

A staff channel is how members approve and control the agent. It is not a
public network.

- No `NETWORKS`, no interaction kinds, no floors of its own, no
  `on_network_deletion`, and no row in `conv_private_kinds`.
- The adapter implements `ChannelPort` in
  [src/kazsocial/modules/channels/ports.py](../src/kazsocial/modules/channels/ports.py).
  It does not implement `NetworkPort`.
- An approval card is a message with buttons. Sending it still goes
  through `HttpClientPort`. The decision is a row the governor already
  owns. Your adapter does not tally it.
- Linking a member uses a one-time code. The second redeem fails, and a new
  code for a member replaces the earlier one. The
  sample simulator is not the production link store. It shows the rule:

```python runnable
class DeskChannelSimulator:
    """Approval cards and a one-time link code. A code works once."""

    def __init__(self) -> None:
        self.cards: list[dict[str, object]] = []
        self._codes: dict[str, str] = {}

    def send_card(
        self, text: str, draft_id: str, version: str, buttons: tuple[str, ...] = (),
    ) -> None:
        """Record one approval card bound to the draft version it shows.

        A card has buttons. The labels are the developer's. This records them.
        """
        if not str(draft_id).strip() or not str(version).strip():
            raise ValueError("unbound card")
        if not buttons:
            raise ValueError("card has no buttons")
        self.cards.append({
            "text": text, "draft_id": draft_id, "version": version, "buttons": buttons,
        })

    def issue_code(self, member: str) -> str:
        """A fresh code for one member. It replaces that member's earlier code."""
        import uuid

        if not isinstance(member, str) or not member.strip():
            raise ValueError("unknown member")
        self._codes = {code: held for code, held in self._codes.items() if held != member}
        code = uuid.uuid4().hex
        self._codes[code] = member
        return code

    def redeem(self, code: str) -> str:
        """The member, once. A second redeem of the same code fails."""
        member = self._codes.pop(code, "")
        if not member:
            raise ValueError("unknown code")
        return member


def demo_simulator() -> None:
    """A card stays here. A link code is spent on the first redeem."""
    sim = DeskChannelSimulator()
    sim.send_card("approve", "draft-1", "1", ("approve",))
    assert sim.cards == [{
        "text": "approve", "draft_id": "draft-1", "version": "1", "buttons": ("approve",),
    }]
    try:
        sim.send_card("approve", "draft-1", "1")
    except ValueError as exc:
        assert str(exc) == "card has no buttons"
    else:
        raise AssertionError("a card with no buttons was accepted")
    try:
        sim.send_card("approve", "", "")
    except ValueError as exc:
        assert str(exc) == "unbound card"
    else:
        raise AssertionError("a card accepted a blank version")
    first = sim.issue_code("member-1")
    second = sim.issue_code("member-2")
    assert first != second
    assert len(first) == 32
    assert sim.redeem(first) == "member-1"
    assert sim.redeem(second) == "member-2"
    try:
        sim.redeem(first)
    except ValueError as exc:
        assert str(exc) == "unknown code"
    else:
        raise AssertionError("a one-time code was redeemed twice")


if __name__ == "guide_example":
    demo_simulator()
```

The production link store is `PostgresChannelLinks` in the module
`kazsocial.modules.channels.adapters.store_postgres`; the port it implements is
`ChannelLinkStore` in `kazsocial.modules.channels.ports`. A code seen twice
links nobody.

One reading for a staff channel. Section 2's floors are for a network. A
staff channel declares none. The rows `no floors` and `no network id` are
network-only. Require `storage`, `channels`, and `security`, as the channel
starter does, because the migration needs the tenants table. A stub
`send_card` raises `NotWired` without calling the platform. An `OutgoingCard`
carries `buttons` and no draft id or version; the desk stores the draft and
the version with the card. The sample simulator records `draft_id` and
`version` beside the buttons, to show which draft a card was for. Use the platform's header
names. Do not keep a rewritten sample name the platform does not use.
`verify_webhook` is pure. It returns `False` when the secret, a required
header or the timestamp is missing or wrong, and a real boolean when it can
verify the request. It never raises `NotWired`. Reserve `NotWired` for an
outward stub, such as `send_card`. A best practice is not a floor
unless the notes say you chose the stricter reading. `handshake` echoes a
challenge the platform defines, and an empty request returns `None`. A
staff channel does not set `INTAKE`. A stub sends nothing and names no
host. `OutboundRequest.timeout_s` defaults to 30.0; keep that default when
the platform states no timeout. Do not invent a rate. A figure stated as a
recommendation is a maximum only when the notes say you chose the stricter
reading. A value equal to that maximum is allowed. Do not declare a number
the platform did not state. `verify_webhook` receives the resolved secret,
not the `secret://` reference. A staff channel has no monitored-email input
unless the platform requires one. A channel send does not take a `Permit`.
KazSocial journals the call. Do not store inbound text as something a member
said. Notes and comments may be English. Titles and notices are English
and Arabic. `kernel` is the range `>=0.1,<1`. The package version `0.0.0`
is not that range.

**A card whose words are gone.** A card in a staff chat shows the drafted
reply, which may quote a person. When the stored words go (the message is
deleted or edited, the person is erased or opts out, or the right to keep a
private text ends) the desk replaces the card, decided or not, with one that
says so, with no words, no draft and no button. It calls `update_card`, or
`delete_message` where the app cannot edit. Declare `Capability.EDITS` for
the first and `Capability.DELETES` for the second in `kinds.py`; a kind that
declares any capability is read from that list alone. An adapter that can do
neither raises `NotWired` from both, or declares neither: the card stays,
the event `channel.card_not_cleared` is written and a warning is logged, and
**the operator deletes that message in the chat app by hand**. No stop switch
holds this back, because it only removes words; a suspended organisation and
a switched-off channel wait. A failed call is tried again at a stored time
and given up after seven days, with the same event. Both calls must be safe
to repeat. Under a legal hold that keeps the stored card text, the card is
left as it is until the hold ends; an edit and a network's deletion are not
held. What a published reply itself quotes on the public platform is out of
KazSocial's reach. A card sent just before the process died, and so never
recorded, cannot be found again.

### The channel contracts

These tables come from the code: `scripts/gen_guide_contracts.py` writes
them, and `tests/test_guide_contracts.py` fails when a guide is behind. Both
guides print the same rows.

**The methods.** Every method of `ChannelPort`, `ChannelLinkStore` and
`NetworkPort`, with its parameters. The desk and the outbox call
`ChannelPort.send_message` through the journal: the desk answers a typed
command, and the outbox sends a queued message. The stop switch holds both.

<!-- contract:methods -->
`ChannelPort`

```text
verify_webhook(headers: Mapping[str, str], body: bytes, secret: str) -> bool
handshake(headers: Mapping[str, str], query: Mapping[str, str], body: bytes) -> WebhookReply | None
parse_webhook(headers: Mapping[str, str], body: bytes) -> tuple[IncomingMessage, ...]
connect(ctx: Context, connection: ChannelConnection, webhook_url: str) -> ConnectionCheck
disconnect(ctx: Context, connection: ChannelConnection) -> None
health(ctx: Context, connection: ChannelConnection) -> ConnectionCheck
start_receiving(ctx: Context, connection: ChannelConnection) -> None
stop_receiving(ctx: Context, connection: ChannelConnection) -> None
register_commands(ctx: Context, connection: ChannelConnection, commands: tuple[CommandSpec, ...]) -> None
send_message(ctx: Context, connection: ChannelConnection, chat_id: str, message: OutgoingMessage) -> SentMessage
send_card(ctx: Context, connection: ChannelConnection, chat_id: str, card: OutgoingCard) -> SentMessage
update_card(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, card: OutgoingCard) -> None
edit_message(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, message: OutgoingMessage) -> None
delete_message(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str) -> None
acknowledge(ctx: Context, connection: ChannelConnection, callback_ref: str, text: str | None = None) -> None
send_file(ctx: Context, connection: ChannelConnection, chat_id: str, file: OutgoingFile) -> SentMessage
download_file(ctx: Context, connection: ChannelConnection, file: FileRef, max_bytes: int) -> bytes
send_typing(ctx: Context, connection: ChannelConnection, chat_id: str) -> None
react(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, emoji: str) -> None
start_thread(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, title: str) -> str
open_direct_chat(ctx: Context, connection: ChannelConnection, chat_user_id: str) -> str
chat_info(ctx: Context, connection: ChannelConnection, chat_id: str) -> ChatInfo
user_info(ctx: Context, connection: ChannelConnection, chat_user_id: str) -> ChatUser
delivery_status(ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str) -> DeliveryReceipt
leave_chat(ctx: Context, connection: ChannelConnection, chat_id: str) -> None
```

`ChannelLinkStore`

```text
issue_code(ctx: Context, member_id: MemberId, kind: str, connection_id: ChannelConnectionId) -> LinkCode
redeem_code(ctx: Context, connection_id: ChannelConnectionId, code: str, chat_user_id: str, chat_type: ChatType, direct_chat_id: str) -> ChannelLink | None
take_attempt(ctx: Context, kind: str, chat_user_id: str) -> bool
member_for(ctx: Context, kind: str, chat_user_id: str) -> MemberId | None
links_of(ctx: Context, member_id: MemberId) -> tuple[ChannelLink, ...]
card_recipients(ctx: Context, connection_id: ChannelConnectionId) -> tuple[ChannelLink, ...]
list_links(ctx: Context, page: PageRequest, kind: str | None = None) -> PageOf[ChannelLink]
unlink(ctx: Context, link_id: ChannelLinkId) -> None
set_direct_chat(ctx: Context, link_id: ChannelLinkId, direct_chat_id: str) -> None
```

`NetworkPort`

```text
capabilities(ctx: Context, account_id: ConnectedAccountId) -> NetworkCapabilities
text_length(ctx: Context, text: str) -> int
floors(ctx: Context) -> tuple[NetworkFloor, ...]
check(ctx: Context, proposed: ProposedAction) -> tuple[FloorVerdict, ...]
start_connect(ctx: Context, workspace_id: WorkspaceId, redirect_uri: str) -> ConnectStart
finish_connect(ctx: Context, state: str, code: str) -> ConnectedAccount
disconnect(ctx: Context, account_id: ConnectedAccountId) -> None
verify_webhook(headers: Mapping[str, str], body: bytes) -> bool
accept_challenge(query: Mapping[str, str]) -> str | None
receive(headers: Mapping[str, str], body: bytes) -> tuple[ReceivedInteraction, ...]
fetch_new(ctx: Context, account_id: ConnectedAccountId, cursor: str | None) -> FetchResult
conversation(ctx: Context, account_id: ConnectedAccountId, external_id: str) -> tuple[ReceivedInteraction, ...]
publish(ctx: Context, permit: Permit, account_id: ConnectedAccountId, content: OutgoingContent) -> EffectResult
reply(ctx: Context, permit: Permit, account_id: ConnectedAccountId, in_reply_to_external_id: str, content: OutgoingContent) -> EffectResult
send_private(ctx: Context, permit: Permit, account_id: ConnectedAccountId, conversation_external_id: str, content: OutgoingContent) -> EffectResult
delete(ctx: Context, permit: Permit, account_id: ConnectedAccountId, external_id: str) -> EffectResult
reconcile(ctx: Context, account_id: ConnectedAccountId, effect_id: EffectId) -> EffectResult
lookup_person(ctx: Context, account_id: ConnectedAccountId, external_user_id: str) -> PersonProfile | None
deletions(ctx: Context, account_id: ConnectedAccountId, since: datetime) -> tuple[NetworkDeletion, ...]
```
<!-- /contract:methods -->

**The connection.** Every `ChannelPort` method takes it, except the three that
read a webhook before the organisation is known: `verify_webhook`, `handshake`
and `parse_webhook`. Its `secret_refs`
are vault references, never secrets; the desk reads `bot_token` and
`webhook_secret` from them. Every method the port declares is required: an
app that lacks a feature refuses it before acting (a pure method answers the
closed value, an outward one raises `NotWired`). None is optional.

<!-- contract:connection -->
| Field | Type | Default |
|---|---|---|
| `id` | `ChannelConnectionId` | `-` |
| `kind` | `str` | `-` |
| `name` | `str` | `-` |
| `adapter` | `str` | `-` |
| `workspace_id` | `WorkspaceId \| None` | `None` |
| `bot_identity` | `str` | `''` |
| `settings` | `Mapping[str, str]` | `dict()` |
| `secret_refs` | `Mapping[str, str]` | `dict()` |
| `mention_gated` | `bool` | `True` |
| `groups_allowed` | `bool` | `False` |
| `linked_only` | `bool` | `True` |
| `enabled` | `bool` | `True` |
| `default_locale` | `Locale` | `Locale.EN` |
<!-- /contract:connection -->

**The capabilities.** A chat app declares what it really supports in its own
`kinds.py`, as `ChannelCapability(id, title, capability)` items. The central
map is only the built-in fallback. This is the closed list of values:

<!-- contract:capabilities -->
| Member | Value |
|---|---|
| `BUTTONS` | `buttons` |
| `FORMS` | `forms` |
| `THREADS` | `threads` |
| `FILES` | `files` |
| `VOICE_NOTES` | `voice_notes` |
| `EDITS` | `edits` |
| `DELETES` | `deletes` |
| `REACTIONS` | `reactions` |
| `DELIVERY_RECEIPTS` | `delivery_receipts` |
| `READ_RECEIPTS` | `read_receipts` |
| `TYPING` | `typing` |
| `MENTIONS` | `mentions` |
| `GROUPS` | `groups` |
| `COMMAND_MENU` | `command_menu` |
| `RICH_TEXT` | `rich_text` |
| `WEBHOOKS` | `webhooks` |
| `LONG_POLLING` | `long_polling` |
| `LENGTH` | `length` |
| `SOCKET` | `socket` |
| `PROACTIVE` | `proactive` |
| `END_TO_END` | `end_to_end` |
<!-- /contract:capabilities -->

**The card and its buttons.** A button's id field is `payload`: an opaque,
signed reference, never an instruction. A card carries no draft id or
version. The approval request carries the draft and the version, and the desk
stores them with the card (`channel_approval_cards.draft_id`,
`draft_version`); do not encode them in the button text.

<!-- contract:card -->
`OutgoingCard`

| Field | Type | Default |
|---|---|---|
| `title` | `str` | `-` |
| `body` | `str` | `-` |
| `locale` | `Locale` | `Locale.EN` |
| `facts` | `tuple[tuple[str, str], ...]` | `()` |
| `buttons` | `tuple[Button, ...]` | `()` |
| `text_fallback` | `str` | `''` |
| `image_ref` | `str \| None` | `None` |
| `thread_ref` | `str \| None` | `None` |
| `expires_at` | `datetime \| None` | `None` |

`Button`

| Field | Type | Default |
|---|---|---|
| `label` | `str` | `-` |
| `payload` | `str` | `-` |
| `style` | `ButtonStyle` | `ButtonStyle.DEFAULT` |
| `url` | `str \| None` | `None` |
<!-- /contract:card -->

A card lasts as long as its approval request, and the core fills
`expires_at` from it; a press after the card ran out is refused with a message
(`PolicyRefused`, policy `approval.member`).

**The parsed message.** `parse_webhook` returns `IncomingMessage` items; it
does not return a record of your own. `button_payload` is what the button
carried, and `callback_ref` is what `acknowledge` takes. **Threads.** Where a thread hangs under one message (Slack, Teams,
Discord), set `THREADS_UNDER_MESSAGES = True` on the class and wire
`start_thread`: it returns the thread under that message, the existing one if
there is one. `send_message` and `send_card` send into `thread_ref`, and
`parse_webhook` reports a message inside a thread with the parent chat as
`chat_id` and the thread as `thread_ref`. The desk then keeps one approval, its
edit and its new card in one thread, and answers a command where it was typed.
A thread that cannot be opened keeps no message back. Without the flag, as
Telegram, nothing changes. `runtime.channels.reply_in_thread(ctx,
connection_id, chat_id, thread_ref, message)` sends into a thread.

<!-- contract:parsed-message -->
| Field | Type | Default |
|---|---|---|
| `kind` | `MessageKind` | `-` |
| `chat_id` | `str` | `-` |
| `chat_type` | `ChatType` | `-` |
| `sender_id` | `str` | `-` |
| `external_id` | `str` | `-` |
| `received_at` | `datetime` | `-` |
| `sender_name` | `str` | `''` |
| `text` | `str` | `''` |
| `thread_ref` | `str \| None` | `None` |
| `reply_to` | `str \| None` | `None` |
| `mentions_bot` | `bool` | `False` |
| `command` | `str \| None` | `None` |
| `args` | `tuple[str, ...]` | `()` |
| `button_payload` | `str \| None` | `None` |
| `callback_ref` | `str \| None` | `None` |
| `form_values` | `Mapping[str, str]` | `dict()` |
| `files` | `tuple[FileRef, ...]` | `()` |
| `receipt_state` | `DeliveryState \| None` | `None` |
| `locale_hint` | `Locale \| None` | `None` |
| `connection_id` | `ChannelConnectionId \| None` | `None` |
<!-- /contract:parsed-message -->

**Acknowledging a press.** `acknowledge` answers within the app's deadline.
It returns nothing: the acknowledgement is the answer. `callback_ref` comes
from the parsed message, and `text` is optional. `ApprovalDesk.receive` calls it
once for each press that carries a `callback_ref`, after the decision is
stored, with a short English and Arabic `text` that says whether the press was
counted. It waits at most 2.5 seconds. A failure or a timeout is logged and
changes nothing about the decision. An app that needs no acknowledgement leaves
the method `NotWired`, as an outward stub. An app that must be answered in the
body of the HTTP reply, with no call of its own, is not supported.

<!-- contract:acknowledge -->
`acknowledge(ctx, connection, callback_ref, text=None)`

| Parameter | Type | Default |
|---|---|---|
| `ctx` | `Context` | `-` |
| `connection` | `ChannelConnection` | `-` |
| `callback_ref` | `str` | `-` |
| `text` | `str \| None` | `None` |
<!-- /contract:acknowledge -->

**Linking a member.** `ApprovalDesk.issue_code(ctx, member_id)` issues the
one-time code; the member types it in a direct chat, and
`ApprovalDesk.receive` reads it and redeems it. Set `chat_type` to
`ChatType.DIRECT` only for a chat the sender alone reads: a code seen anywhere
else is spent and links nobody, and approval cards go to the chat that linked.
A kind you do not know is not direct. The production store is
`PostgresChannelLinks` in
[kazsocial.modules.channels.adapters.store_postgres](../src/kazsocial/modules/channels/adapters/store_postgres.py),
implementing `ChannelLinkStore`: `issue_code`, `redeem_code`,
`take_attempt`, `member_for`, `links_of`, `card_recipients`, `list_links`,
`unlink` and `set_direct_chat`. A code is spent once: the second redeem
links nobody. A code expires after 15 minutes (`CODE_TTL`), and a new code
replaces that member's earlier one on that connection.

**From a press to the governor.** Your adapter does not call the governor.
`parse_webhook` turns the press into an `IncomingMessage` whose
`button_payload` is the card's payload. `ApprovalDesk.receive` resolves the
link and the card and writes the decision (`approval_decisions`). The worker
resumes the waiting run, the governor permits, and the reply is sent.
Nothing in your adapter tallies the decision.

**The webhook "secret".** `verify_webhook(headers, body, secret)` receives the
value resolved from the connection's `webhook_secret` reference. Some apps
sign with a public key, not a secret: it is still the value at that
reference, it is still not echoed anywhere, and an empty or unproved value is
`False`.

**Signatures.** Nobody writes cryptography in a module. In `verify_webhook`,
declare the platform's `SignatureScheme` and return
`verify_signed_request(scheme, secret, headers, body, now=…, tolerance_s=…)`
from `kazsocial.modules.security.ports`; it covers HMAC (SHA-256, or SHA-1 or SHA-512 with `digest=SignatureDigest...`), Ed25519, and
with `algorithm=PublicKeyAlgorithm...` RSA (`RSA_PKCS1V15`, `RSA_PSS`) and
`ECDSA_P256` (DER, or 64 raw bytes with `ecdsa_raw=True`). For those three the
account's webhook secret is the platform's public key, as PEM with
`secret_encoding=SignatureEncoding.TEXT`, and the fixture names a `wrong_secret`.
It answers `False` for every failure. `verify_signed_request` compares in
constant time; do not compare a signature yourself. `RequestSignerPort`
(`security.signing.ed25519`, `security.signing.hmac_sha256`) is for code that
holds a `Context` and a `SecretRef`.

**A signed token.** A platform that sends a JWT instead of signing the body:
declare `WEBHOOK_KEYS` on your adapter class and pass the same object to
`verify_signed_request` in `verify_webhook`.

```text
WEBHOOK_KEYS = TokenScheme(
    algorithm=TokenAlgorithm.RS256, keys_url="https://place.example/.well-known/jwks.json",
    issuer="https://place.example", body_claim="")
```

The algorithm is yours (`RS256`, `PS256`, `ES256`, `EdDSA`), never the token's.
The account's webhook secret is the audience the token must name (your app's id
there). The core reads the key set through the pinned client, keeps it an hour,
and reads it again, at most once in five minutes, when a token does not verify.
A token needs `exp`; `tolerance_s` is the clock's leeway. Without `body_claim`
(a claim holding the body's SHA-256 in hex) it proves who sent the request and
not what it says: the fixture then names `no_body_binding` with the platform's
page. The fixture's `keys` is the key set the check uses. A staff channel has no
such reading yet.

A signature does not refuse a replay. The same signed request inside the
tolerance window verifies again, because the verifier keeps no state. The
receiver that stores the effect refuses it: the approval desk decides a card
once (its row leaves `pending`), and the effect journal claims one
request-and-link key once. Store the effect under its platform id, and let
that store refuse the second.

**A fixture for a public key or a token.** `fixtures.py` may not import a
signing library. Sign with a key you made up, with `fixture_signature` and
`fixture_public_key` from `kazsocial.modules.security.ports`:

```text
SEED = "00" * 32   # Ed25519: 64 hex characters. RSA and ECDSA: a PEM private key.

def sign(body):
    signature = fixture_signature(SignatureAlgorithm.ED25519, SEED, TIMESTAMP + body)
    return {"x-place-signature": signature.hex(), "x-place-timestamp": TIMESTAMP.decode()}

SIGNED_WEBHOOK = {"secret": fixture_public_key(SignatureAlgorithm.ED25519, SEED),
                  "wrong_secret": fixture_public_key(SignatureAlgorithm.ED25519, "11" * 32),
                  ...}
```

One runnable example per algorithm, from the channel starter: HMAC-SHA256 with
RFC 4231's vector, Ed25519 with RFC 8032's. The scheme is data: only these
fields change between platforms.

```python runnable
def demo_hmac() -> None:
    """RFC 4231, case 2: HMAC-SHA256("Jefe", "what do ya want for nothing?")."""
    from kazsocial.modules.security.ports import (
        SignatureEncoding,
        SignatureScheme,
        verify_signed_request,
    )

    scheme = SignatureScheme(
        signature_header="x-signature",
        timestamp_header=None,
        message_id_header=None,
        signed="{body}",
        signature_encoding=SignatureEncoding.HEX,
        signature_prefix="",
        secret_encoding=SignatureEncoding.TEXT,
        secret_prefix="",
    )
    headers = {
        "x-signature": "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843",
    }
    body = b"what do ya want for nothing?"
    assert verify_signed_request(
        scheme, "Jefe", headers, body, now=0, tolerance_s=0,
    ) is True
    assert verify_signed_request(
        scheme, "Jefe", headers, body + b" ", now=0, tolerance_s=0,
    ) is False


if __name__ == "guide_example":
    demo_hmac()
```

```python runnable
def demo_ed25519() -> None:
    """RFC 8032, section 7.1, test 1: the public key, the empty message, the signature."""
    from kazsocial.modules.security.ports import (
        SignatureAlgorithm,
        SignatureEncoding,
        SignatureScheme,
        verify_signed_request,
    )

    scheme = SignatureScheme(
        algorithm=SignatureAlgorithm.ED25519,
        signature_header="x-signature",
        timestamp_header=None,
        message_id_header=None,
        signed="{body}",
        signature_encoding=SignatureEncoding.HEX,
        signature_prefix="",
        secret_encoding=SignatureEncoding.HEX,
        secret_prefix="",
    )
    public_key = "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
    signature = (
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
        "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
    )
    headers = {"x-signature": signature}
    assert verify_signed_request(
        scheme, public_key, headers, b"", now=0, tolerance_s=0,
    ) is True
    assert verify_signed_request(
        scheme, public_key, headers, b"x", now=0, tolerance_s=0,
    ) is False


if __name__ == "guide_example":
    demo_ed25519()
```

**A scheme that proves nothing is refused.** `SignatureScheme` checks itself
where it is written, with a `ConfigError` in English and Arabic: the template
must include `{body}`; a declared timestamp or message id header must appear
in the template; a timestamp or message id field must have its header declared; a field
other than `body`, `timestamp`, `message_id` and `url` is unknown, as is an
algorithm, encoding or time unit the core does not have; a brace must
close; the signature header and the separator must not be empty; and a shared
token signs nothing, so it declares no timestamp header, no message id header
and an empty template. A platform that needs one of these is named with its
page instead of loosening the rule.

**The bot token.** A channel connection holds no token. Its
`secret_refs["bot_token"]` is the `secret://<uuid>` vault reference. Resolve
it with `SecretStorePort.resolve`, and `reveal` it only into the
Authorization header. Store neither the token nor a copy of it in a row.

**INTAKE and a channel webhook.** `INTAKE` is a network's receiving mode
(`polling`, `webhook`, `stream`). A staff channel does not set it. A channel's
webhook is for `ApprovalDesk.receive`, which calls `verify_webhook` and then
`parse_webhook`. The desk does not call `receive`: that is a network's.
`ChannelService.receive_webhook`, on the runtime as `runtime.channels`, takes
the raw request: the webhook key names one organisation and one connection,
and that connection's desk handles it. `connections.create_connection` returns
the key once, in `settings["webhook_key"]`; only its digest is stored. An
unknown key, a bad signature and a stale timestamp get the same 401, and
nothing is stored. A press or a message the organisation's rules refuse does
not raise: the delivery is answered 200, the other messages in it are handled,
and a presser is told through `acknowledge`. A text decision (`approve <id>`)
gets no answer, counted or refused. A database fault raises: answer it with HTTP 503, so the
chat app sends again. The web application serves it at
`hooks/channels/{webhook_key}`; without it, your own HTTP server calls
`receive_webhook`.

**A verification ping.** `handshake` computes the answer: return a
`WebhookReply` the app accepts, and `parse_webhook` returns `()` for the ping.
`handshake` is pure: an empty request returns `None`. `receive_webhook` calls
it. A request with a body is verified first, a ping included, so an unsigned
ping gets 401 and no answer. A challenge that is only a query has no body to
verify, and `handshake` answers it directly.

**The endpoint of a send.** A stub sends nothing and names no host. There is
no standard `endpoint` key, and the sample simulator answers no URL. When you
wire a send, read the URL from the adapter's config under a key you choose.
`build_runtime` passes `database`, `http`, `secrets`, `allow_private` and
`settings`; give your key as
`module_config={"desk.channel": {"base_url": ...}}`, with your channel's id.
Tests pass a loopback URL.

**A refused card.** A wired method that refuses an argument before anything
leaves, such as a card with no body, raises `RefusedBeforeEffect`, which the
effect journal records as refused. Do not raise `NotWired` for it: the check
refuses a wired channel method that raises `NotWired`, and at run time one
raised inside a send is recorded as an unknown outcome, which is never retried.
The check calls a wired method with a whole card and expects an answer.
After a `RefusedBeforeEffect` the card is tried again. Raise it for a token that
cannot be read and for an answered "too many requests" too. When the chat app
answered and would refuse the same call again (a blocked bot, a chat that does
not exist), raise `RefusedByApp` from `kazsocial.modules.channels.ports`: the
card is settled and not tried again. When it is not known whether the card
arrived (a timeout, a server error, an unreadable answer), raise anything else:
an unknown send is never repeated.

**A privacy policy.** A module ships none. The organisation publishes its
own; the module records the platform's terms and its data duties in
`TERMS.md`.

### The supported composition

Do not assemble the runtime by hand. `build_runtime` in
[src/kazsocial/composition](../src/kazsocial/composition/__init__.py) builds the whole
runtime from the installed modules and a documented set of dependencies:
the stores, the governor, the effect service, the drafting service, the flow
loop, the `Host`, the one worker, and one desk per chat connection.

```python
from kazsocial.composition import RuntimeNeeds, build_runtime

runtime = build_runtime(RuntimeNeeds(
    database=database,         # the relational store (storage)
    registries=registries,     # registries_at_start(loader.find_modules())
    modules=modules,           # the installed modules
    secrets=secrets,           # the secret store the adapters resolve references with
    models=models,             # the chat model the drafting service asks
    policies=policies,         # optional: the organisation's rule store
    moderation=moderation,     # optional: the organisation's moderation store
    connections=connections,   # the chat connections, one desk each
))
await runtime.start()          # the one worker runs stored work
# ...
await runtime.stop()           # nothing stays open or claimed
```

`http` defaults to the pinned HTTP client, and `registry` to an adapter
registry built from the modules. `clock`, `allow_private` and `lease_s` are
the worker's clock, the local-address flag for the adapters, and the claim
lease.

`module_config` is each adapter's own configuration: `endpoint`, `base_url`,
`secret`, `now`, `http`, and anything else your adapter reads. Its keys are a
module id or a network or channel id, such as `"channel.telegram"`; the
adapter id wins over the module id. A platform's real host address goes there,
as `base_url` (or the key your adapter reads). An adapter gets the shared
mapping (`database`, `http`, `secrets`, `allow_private`, `settings`) and its
own entries only, so one module's secret never reaches another. A key that
names no installed module or adapter is refused, and `settings` cannot be
replaced. `build_registry(modules, registries, config,
module_config=...)` takes the same mapping. Passing a built `registry` is the
other way to configure an adapter; give one or the other, not both.

A network adapter that needs one of the runtime's own services does not take
it from `module_config`. It says so on its class, and `build_runtime` lends it
those calls and no others before it returns:

```python
class PlaceNetwork(Adapter, NetworkPort):
    runtime_needs = {"store": ("save_account", "get_account"), "journal": ("get",)}
```

Each name becomes `self.config[name]`. `store` lends `save_account`,
`get_account`, `get_person`, `get_interaction` and `template_name`; `journal` lends `get`;
`flows` lends `runs_for_interaction`; `objects` lends `get`. Any other name or call stops the build.
A value you gave in `module_config` under the same name is kept. An adapter
that declares nothing gets nothing new.

You own the database, the HTTP client and the registries you pass in: close
them when you are done. The runtime owns only the worker's task, and `stop`
ends it.

`policies` and `moderation` default to the built-in Postgres stores. They
read the rules a decision needs: subject policies, quiet hours, blackout
periods, posting caps and crisis mode; moderation policies and blocklist
matches. No stored rule is an empty answer, and a read that fails raises, so
the governor denies. The same store writes quiet hours, blackout periods,
posting caps, reply rules, crisis mode and escalations, and
`PostgresApprovalStore` writes approval policies. Each write checks the right
and leaves an audit line in the same transaction. A send past a posting cap is
held until the cap allows it. Subject policies are written there too;
escalation rules are not yet (`NotWired`). The services that write the rules are
built as `runtime.rules`.
The moderation store saves policies, verdicts and blocklists. `build_runtime`
gives the `Governor` the outgoing checks (`publish=`), which allow, ask a person
or refuse as the policy and the blocklists say, and the `FlowService` `triage=`,
which sorts each new message first. A composition of your own gives both or
neither.

The connection is a `ChannelConnection`. Its `secret_refs` name the bot token
and the webhook secret in the vault; the composition passes the references,
never the secret. A request belongs to the organisation: it is opened once,
and its cards go to every eligible reviewer through the connection where that
reviewer is linked, across every active connection. Each desk is
`runtime.desk_for(connection_id)`.

A press is a decision the desk stores. The worker resumes the waiting run,
the governor permits, and the send runs. Nothing in your adapter tallies the
decision or sends the reply.

The example below goes from an incoming message to one approved, sent reply.
It is not the first run of an installation: it fails on a database that holds
only the schema. These rows must be there already:

- the organisation and its first member (`create_tenant`);
- its profile, with the network, the staff channel and approval on
  (`apply_profile`);
- a workspace (`create_workspace`);
- the reviewer: a member who may approve (`add_member`, `grant`);
- an active staff connection with its secrets (`create_connection`);
- the reviewer's chat linked to that connection (`issue_code`, then
  `/link <code>`).

[scripts/first_reply.py](../scripts/first_reply.py), printed under "From an
empty database to one approved reply", makes all of them: start there the
first time. The example creates the account, the interaction and the draft
through documented calls only, and it runs exactly as printed:
`tests/test_runtime_repair.py`
(`test_the_composition_example_in_both_guides_runs`) executes it over those
rows, with simulators for the network and the staff channel.

```python runtime
async def demo(
    database, registries, modules, secrets, models, registry,
    ctx, account, cursor, interaction, draft, version, press,
) -> None:
    """From one incoming message to one approved, sent reply."""
    from kazsocial.composition import RuntimeNeeds, build_runtime

    runtime = build_runtime(RuntimeNeeds(
        database=database, registries=registries, modules=modules,
        secrets=secrets, models=models, registry=registry,
    ))
    await runtime.store.save_account(ctx, account)
    batch = await runtime.store.advance_intake(ctx, cursor, (interaction,))
    draft_id = await runtime.store.create_draft(ctx, draft, version)
    await runtime.flow.reply_now(ctx, batch.interaction_ids[0], draft_id)  # asks
    await press(draft_id)            # the reviewer approves in their chat app
    await runtime.worker.pass_once()  # resumes the waiting run, then sends the reply
```

`account`, `cursor`, `interaction`, `draft` and `version` are the new rows: the
connected account, its intake cursor, the incoming interaction and the draft
that answers it. `press` is the reviewer's chat app: it decides the card.
`reply_now` asks the governor; a public reply that needs approval stores the
waiting run, opens the request once and sends each reviewer's card through the
connection where that reviewer is linked.
It works for a public and a private draft, a module's own action included, and
returns an `EffectResult`, or `ApprovalPending` (with the run id) while a
person must approve. A refusal after the approval is recorded as the
`flows.run_refused` event with its reason.
`runtime.worker.pass_once()` runs one worker pass, which resumes the waiting
run and sends the reply.

To add a module to an organisation that has a profile, give `add_module` the
organisation's own `query` and `write`: in a test, the profile's settings
text; with a database, the owner's connection, as in section 2. A wired send uses the connection's
adapter, with the URL from that adapter's config; tests pass a loopback URL.

### From an empty database to one approved reply

The script below is the whole way from an empty Postgres to one reply that a
person approved. It is kept at
[scripts/first_reply.py](../scripts/first_reply.py) and
`tests/test_empty_to_reply.py` runs it exactly as printed. It needs the
installed `kazsocial` package and a Postgres with pgvector. It uses the built-in
`x.network` with its in-memory simulator, the built-in Telegram channel
against a stand-in on 127.0.0.1, and a stand-in for a local model.

To have such a database on your own machine, with Docker (the password is for
this throwaway server only):

```text
docker run -d --name kazsocial-pg -p 127.0.0.1:5432:5432 -e POSTGRES_PASSWORD=local-only pgvector/pgvector:pg18
docker exec kazsocial-pg createdb -U postgres kazsocial
```

The connection string is then
`host=127.0.0.1 port=5432 dbname=kazsocial user=postgres password=local-only`.
`docker rm -f kazsocial-pg` removes it.

Put the owner's connection string in a file, in keyword form
(`host=... port=... dbname=... user=... password=...`), and run
`python first_reply.py owner.dsn`. It prints three lines: `linked`,
`card sent; nothing published yet` and `replied: A made-up answer.`

The owner need not be a superuser. It needs:

- to own the database (the `public` schema then follows);
- `CREATEROLE`, so that `prepare_runtime_role` can create the runtime's role.
  A role that someone else created can be prepared only if the owner was
  granted it `with admin option`, and it must not bypass row security;
- the `vector` and `pg_trgm` extensions. `vector` is not a trusted extension,
  so unless the owner is a superuser an administrator runs
  `create extension vector` and `create extension pg_trgm` once in the
  database, before the first start.

While a migration runs, an owner who is no superuser lifts forced row security
from its own tables inside that transaction and forces it again before it
commits, so an upgrade reaches every organisation's rows. It locks those tables
meanwhile: stop the runtime while you upgrade.

What the steps do, and what to change for a real installation:

1. **Database owner.** `kazsocial.start` applies every installed module's
   migrations and installs the rules.
2. **Database owner.** `prepare_runtime_role` creates the role the runtime
   connects as: no superuser, no `bypassrls`, and no right to create an
   organisation. Row security does not hold for the owner, so never run the
   runtime as the owner. Call it again after an upgrade: it grants what exists
   now. A table with no `tenant_id` (one of a module's `global_tables`) is
   shared by every organisation, so the role may only read it: rows go into it
   by a migration, as the owner. The role has no right at all on `users` and
   the sign-in tables; a module reaches a person through identity's calls.

   It refuses the role, and changes nothing, when the role would still reach
   more than that: through another role it inherits from or may `SET ROLE`
   to, by a grant to `public` or on a column, by owning any object, by a
   default privilege on tables or schemas, with `CREATEROLE`, `REPLICATION` or
   a predefined `pg_` role, with `CREATE` on a schema or the database, or
   through a view or foreign table without `security_invoker`. Take that right
   away, then call it again.
3. **Database owner.** `PostgresTenantStore.create_tenant`, on the owner's
   connection, creates the organisation, its built-in roles and its first
   member, who holds the `owner` role, in one transaction. Under any other role
   the database refuses, and that role reads only the organisation it is bound
   to. `set_status` is the owner's too.
4. **Database owner.** `apply_profile` turns modules and options on. To add
   your module to an organisation that already has a profile, call
   `add_module`.

   Then **the runtime's role, as the organisation's first member:**
   `create_workspace`, `create_user`, `add_member` and `grant`. Each change
   names the acting member, who must hold the permission for it, and is audited
   in the same transaction. Nobody grants a permission they do not hold. The
   last active administrator cannot be suspended, removed or lose the grant. A
   suspended member holds nothing from that moment, and a press on a card they
   already have is refused.
5. **Runtime's role.** `BuiltinVault.put` seals a secret in the database under
   the key in the master key file (32 random bytes). Keep that file, back it
   up, and never put it in the database or the repository. The script makes a
   new one in a temporary folder because its database is thrown away with it. A
   database connection string is not read through the vault: your own class
   answers `reveal_connection`.
6. **Runtime's role,** as every step from here. `build_runtime` builds the
   runtime. `module_config` gives each adapter its own configuration: put the
   platform's real host there. What an adapter declares in `runtime_needs` is
   lent to it before this call returns.
7. `runtime.connections.create_connection` stores the staff connection and
   returns its webhook key once. `desk.issue_code` gives a member a code; the
   member sends `/link <code>` to the bot, and `runtime.channels
   .receive_webhook` takes that message and every later button press.
8. `start_connect` and `finish_connect` store the network account.
   `runtime.flow.create` stores one flow.
9. `runtime.start()` starts the one worker. A message comes in, the flow
   drafts, the governor asks, and the card goes to the reviewer. Nothing is
   published yet.
10. **The reviewer** presses once, and the worker publishes the reply.


For your own network, replace the `x.network` lines: give your adapter its
simulator in its config, connect its account, and receive through
`runtime.host.poll` or `runtime.host.webhook` instead of the mention service.

```python script
"""From an empty database to one approved reply.

Run it as:  python first_reply.py owner.dsn

``owner.dsn`` is a file that holds one libpq connection string in keyword form
(``host=... port=... dbname=... user=... password=...``) for the owner of an
empty Postgres database that has pgvector. The network, the chat app and the
model are simulators on this machine. Nothing leaves it.
"""

from __future__ import annotations

import asyncio
import json
import secrets
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

from kazsocial import start
from kazsocial.composition import RuntimeNeeds, build_runtime, prepare_runtime_role
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import new_id
from kazsocial.modules.governor.adapters.approvals_postgres import PostgresKillSwitch
from kazsocial.modules.channels.ports import ChannelConnection, ChannelConnectionId
from kazsocial.modules.flows.ports import Flow, FlowApproval, FlowId, FlowStatus
from kazsocial.modules.identity.adapters.users_postgres import PostgresUserStore
from kazsocial.modules.models.adapters.ollama import OllamaProvider
from kazsocial.modules.networks.x.adapters.simulator import FakeX
from kazsocial.modules.networks.x.ports import XPostRef
from kazsocial.modules.networks.x.services.mentions import XMentionService
from kazsocial.modules.profiles.services.profiles import apply_profile, load_registered
from kazsocial.modules.security.adapters.http import PinnedHttpClient
from kazsocial.modules.security.adapters.vault import BuiltinVault
from kazsocial.modules.security.ports import SecretValue
from kazsocial.modules.storage.adapters.postgres import PostgresDatabase, PostgresMigrator
from kazsocial.modules.tenancy.adapters.authz_postgres import PostgresRoleStore
from kazsocial.modules.tenancy.adapters.tenancy_postgres import (
    PostgresMemberStore,
    PostgresOrgStore,
    PostgresTenantStore,
)
from kazsocial.modules.tenancy.ports import (
    GrantId,
    Principal,
    PrincipalKind,
    RoleGrant,
    Scope,
    ScopeKind,
    TenantKind,
    TenantRequest,
)

HOOK_SECRET = "made-up-webhook-secret"
BOT_TOKEN = "made-up-bot-token"
REVIEWER = 4242


class Connections:
    """Where the database connection strings are kept. Replace it with yours."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def reveal_connection(self, ref: str) -> str:
        return self.values[ref]


class Stand(BaseHTTPRequestHandler):
    """The chat app and the local model, on 127.0.0.1."""

    cards: list[dict] = []

    def do_POST(self) -> None:  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/chat":
            answer = {"message": {"role": "assistant", "content": "A made-up answer."},
                      "done": True}
        else:
            Stand.cards.append(body)
            answer = {"ok": True, "result": {"message_id": len(Stand.cards)}}
        data = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args: object) -> None:
        del fmt, args


def chat_update(number: int, **payload: object) -> tuple[dict[str, str], bytes]:
    """One signed update from the chat app."""
    headers = {"x-telegram-bot-api-secret-token": HOOK_SECRET}
    return headers, json.dumps({"update_id": number, **payload}).encode()


async def until(found):
    """Wait, at most thirty seconds, for *found* to answer."""
    for _ in range(300):
        value = found()
        if value:
            return value
        await asyncio.sleep(0.1)
    raise TimeoutError("The approval card did not arrive.")


async def main(owner: str, key_file: Path) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Stand)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    stand = f"http://127.0.0.1:{server.server_address[1]}"

    # 1. The database: migrations and rules, as the owner.
    connections = Connections()
    connections.values["secret://owner"] = owner
    migrator = PostgresMigrator({"dsn_ref": "secret://owner", "secrets": connections})
    started = await start(migrator, migrator)

    # 2. The role the runtime uses. Row security holds only for a role like this.
    #    A role belongs to the whole Postgres server, so this example makes one of
    #    its own and never changes another installation's. Drop it when you are
    #    done. A real installation keeps one name and one password.
    role = f"kazsocial_example_{secrets.token_hex(8)}"
    password = secrets.token_hex(16)
    await prepare_runtime_role(migrator, role, password)
    connections.values["secret://app"] = f"{owner} user={role} password={password}"
    database = PostgresDatabase({"dsn_ref": "secret://app", "secrets": connections})

    # 3. The organisation and its first member, who owns it. Only the database's
    #    owner may create one.
    tenants = PostgresTenantStore({
        "database": PostgresDatabase({"dsn_ref": "secret://owner", "secrets": connections}),
    })
    tenant = await tenants.create_tenant(TenantRequest(
        name="Made Up Co", name_ar="شركة وهمية", slug="made-up", kind=TenantKind.COMPANY,
        owner_email="owner@example.test",
    ))

    # 4. The organisation's profile: which modules and options are on.
    profiles = load_registered(started.modules)
    written: list[str] = []
    apply_profile(
        profiles["profiles.company"], profiles, started.modules, started.registries,
        str(tenant.id), written.append,
    )
    await migrator.execute(written[0])

    # From here the runtime's role does everything. The owner adds a workspace
    # and a second person, who reviews.
    stores = {"database": database}
    users, members = PostgresUserStore(stores), PostgresMemberStore(stores)
    org, roles = PostgresOrgStore(stores), PostgresRoleStore(stores)
    ctx = Context(
        tenant_id=tenant.id, actor=Actor(ActorKind.SYSTEM, uuid4()), trace_id="first-reply",
        permissions=frozenset({"behaviour.manage"}))  # it creates the flow below
    person = await users.find_by_email("owner@example.test")
    first = await members.member_for_user(ctx, person.id)
    admin = Context(
        tenant_id=tenant.id, actor=Actor(ActorKind.MEMBER, first.id), trace_id="first-reply")
    # A new organisation starts held: nothing is sent until someone starts it.
    async def held(session):
        return await session.fetch_value(
            "select id from kill_switches where tenant_id = %s and scope = 'tenant'", (tenant.id,))

    await PostgresKillSwitch(stores).release(
        admin, await database.transaction(admin, held), "Start")
    workspace = await org.create_workspace(admin, "Main", name_ar="الرئيسي")
    ctx = ctx.in_workspace(workspace.id)
    person = await users.create_user("reviewer@example.test", "Reviewer", Locale.EN)
    member = await members.add_member(
        admin, person.id, email=person.email, display_name="Reviewer")
    reviewer = await roles.role_by_key(ctx, "reviewer")
    await roles.grant(admin, RoleGrant(
        id=GrantId(new_id()), principal=Principal(PrincipalKind.MEMBER, member.id),
        role_id=reviewer.id, scope=Scope(ScopeKind.TENANT),
    ))

    # 5. Secrets, sealed in the database under a key that stays in a local file.
    key_file.write_bytes(secrets.token_bytes(32))
    vault = BuiltinVault({"database": database, "master_key_path": str(key_file)})
    bot = await vault.put(ctx, "chat-bot-token", SecretValue(BOT_TOKEN), purpose="channel")
    hook = await vault.put(ctx, "chat-webhook", SecretValue(HOOK_SECRET), purpose="channel")

    # 6. The runtime, and each adapter's own configuration. A real deployment
    #    puts the platform's host here, such as https://api.telegram.org.
    http = PinnedHttpClient()
    api = FakeX()
    runtime = build_runtime(RuntimeNeeds(
        database=database, registries=started.registries, modules=started.modules,
        secrets=vault, http=http, allow_private=True, idle_s=0.2,
        models=OllamaProvider({"base_url": stand, "model": "local", "http": http}),
        module_config={"channel.telegram": {"base_url": stand}, "x.network": {"api": api}},
    ))
    network = runtime.registry.network("x.network")

    # 7. The staff connection, and the reviewer linked through it.
    connection = await runtime.connections.create_connection(ctx, ChannelConnection(
        id=ChannelConnectionId(new_id()), kind="channel.telegram", name="staff",
        adapter="channel.telegram", enabled=True,
        secret_refs={"bot_token": bot.uri(), "webhook_secret": hook.uri()},
    ))
    webhook_key = connection.settings["webhook_key"]  # shown once: put it in the webhook URL
    desk = await runtime.directory.desk_for(ctx)
    code = await desk.issue_code(ctx, member.id)
    person = {"id": REVIEWER, "is_bot": False, "first_name": "Reviewer"}
    room = {"id": REVIEWER, "type": "private"}
    await runtime.channels.receive_webhook(webhook_key, *_split(chat_update(1, message={
        "message_id": 1, "date": 0, "chat": room, "from": person, "text": f"/link {code}",
    })))
    print("linked")

    # 8. The network account and one flow.
    await api.sim_seed_account(ctx, "madeup")
    begun = await network.start_connect(ctx, ctx.workspace_id, "http://127.0.0.1/back")
    account = await network.finish_connect(ctx, begun.state, "made-up-code")
    await runtime.flow.create(ctx, Flow(
        id=FlowId(new_id()), name="Answer people", status=FlowStatus.ACTIVE,
        trigger_id="flows.interaction", action_id="flows.answer",
        approval=FlowApproval.AUTOMATIC, network_id="x.network",
    ))

    # 9. Start the worker. One message in: the flow drafts, the governor asks,
    #    and a card goes to the reviewer.
    await runtime.start()
    post = await api.sim_inject_post(ctx, "sam", "A made-up post.")
    await api.sim_inject_mention(
        ctx, account.id, "nina", "Please help, @madeup.", in_reply_to=XPostRef(str(post.id)))
    mentions = XMentionService(api, None, None, None, None, None, None, runtime.store)
    await mentions.poll(ctx, account.id)

    def approve_button() -> str | None:
        return next((
            button["callback_data"]
            for card in Stand.cards if "reply_markup" in card
            for row in card["reply_markup"]["inline_keyboard"]
            for button in row if button["callback_data"].startswith("approve:")
        ), None)

    press = await until(approve_button)
    assert await api.sim_published(ctx, account.id) == (), "sent before a person approved"
    print("card sent; nothing published yet")

    # 10. One press, one reply.
    await runtime.channels.receive_webhook(webhook_key, *_split(chat_update(2, callback_query={
        "id": "made-up-press", "from": person, "data": press,
        "message": {"message_id": 2, "chat": room, "date": 0},
    })))
    for _ in range(300):
        published = await api.sim_published(ctx, account.id)
        if published:
            break
        await asyncio.sleep(0.1)
    await runtime.stop()
    assert len(published) == 1, published
    print(f"replied: {published[0].text}")
    server.shutdown()


def _split(update: tuple[dict[str, str], bytes]) -> tuple[dict[str, str], dict[str, str], bytes]:
    """receive_webhook takes the headers, the query and the body."""
    headers, body = update
    return headers, {}, body


if __name__ == "__main__":
    factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(
            main(Path(sys.argv[1]).read_text(encoding="utf-8").strip(), Path(folder) / "master.key"),
            loop_factory=factory,
        )
```

## 6. Publishing, versions, and frozen contracts

Ship the package with `pyproject.toml`. The version is your package
version. The entry point group is `kazsocial.modules`. The entry name is the
module id. Depend on KazSocial. Do not depend on a platform SDK at import
time. Import it inside the adapter method that calls it.

KazSocial's repository import gate does not scan an outside package. The
module check still scans that package's imports of other KazSocial modules.
Keep any SDK import inside the adapter method anyway. Do not edit
KazSocial's gate, and do not add an `sdk_homes` line for a package this
repository does not scan.

`module.toml` `version` is the module version. It is not the kernel
version. `kernel` is the range of KazSocial your manifest accepts, such as
`>=0.1,<1`.

Contract state lives on the manifest. The keys are `contract`,
`contract_fingerprint`, and `contract_decision`. Omitted, `contract` is
`draft`. `frozen` needs a fingerprint and a `contract_decision` greater
than zero. The check knows KazSocial's decided numbers from the installed
package, so it needs no repository checkout. An outside module records its
own decision in `decisions.md` beside `module.toml`, with the same table: a
row whose first cell is the number and whose last cell says **Decided**.
The starter omits the keys, so it stays `draft`. No separate file holds
the contract. It becomes `frozen` only when a working path runs through it.

Step 9 proved these contracts on the simulator. They are the ones a
working path has run through:

- `kazsocial.start`, including registries, migrations, and profile install.
- `DatabasePort.transaction` on the Postgres adapter.
- Profile apply for Personal and for Company.
- The conversation store methods that path calls: accounts, people,
  intake, drafts, versions, and publications.
- The effect journal: begin, finish, perform, and reconcile.
- `FlowService.run` and the answer slot.
- `Governor.decide` and `Governor.permit`, including the database function
  that says whether a request may permit.
- `NetworkPort` on the X simulator: capabilities, floors, check, connect,
  reply, send_private, and reconcile.
- The data fence and drafting a reply.
- The Telegram adapter's webhook check, parse, and card send, and the
  approval card tables.
- The pinned HTTP client, including the address check and the masked bot
  token.
- An empty webhook secret, which refuses the update.

Still unproven, so not frozen: a live account, the official X client,
`fetch_new`, delete, publish, and webhooks on that client, memory,
knowledge, the HTTP API, and the UI.

## 7. Checklist

1. Read the current terms. Write the page and the date. Mark the floors.
2. Copy the network starter or the channel starter. Fill in the name and
   the prefix.
3. Set the manifest id, the prefix, and the table prefix. Require the
   modules whose ports you import, and `storage` when a migration references
   `tenants`.
4. For a network, declare the network id, kinds, public actions and floors.
   A staff channel declares no network id, no interaction kind and no floor.
   Declare held ids. Titles are English and Arabic.
5. Add one option per capability. Point each anchor at real code or a
   real table.
6. Add a setting with a maximum only when the platform states the number. Do not let a profile go past it.
7. Match every record field to a column.
8. Implement the port. Stubs raise `NotWired`. Refuse an empty webhook
   secret. Send HTTP only through `HttpClientPort`. Keep secrets in the
   vault.
9. Add a simulator that does not open a socket. Test it.
10. For a network: `tenant_id`, forced row security, the deletion trigger
    on `kind` and `lifted_at`, and private kinds that you also declare.
    For a channel: `tenant_id` and forced row security, and none of those
    network rows.
11. Run `python -m kazsocial.testing` and your own tests. Both must be clean.
12. Ship the package. Leave the contract `draft` until a working path runs
    through it.
13. A person other than the author reviews the module before it is used.
