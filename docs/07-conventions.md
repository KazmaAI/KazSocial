# How to write a module

Read [docs/06-architecture.md](06-architecture.md) first. A module is a folder
with a `module.toml`. The effects module is the short example:
[src/kazsocial/modules/effects/module.toml](../src/kazsocial/modules/effects/module.toml).

## The manifest

`id` matches the folder. `layer` is 1 to 7. `requires` names modules it
may import. `prefixes` are the starts of every id it registers. Tables
use `table_prefixes` or `table_names`. A table with no tenant is listed
in `global_tables`, and the reason is written next to the migration.

The kernel checks the shape (`shape_problems` in
[src/kazsocial/kernel/gates.py](../src/kazsocial/kernel/gates.py),
`tests/test_kernel_gates.py`).

## Files

| File | What it holds | Example |
|---|---|---|
| `ports.py` | the contract: ports, records, typed ids | [src/kazsocial/modules/effects/ports.py](../src/kazsocial/modules/effects/ports.py) |
| `kinds.py` | tools, actions, networks, floors, held ids, public actions, metrics | [src/kazsocial/modules/conversations/kinds.py](../src/kazsocial/modules/conversations/kinds.py) |
| `options.py` | one `Option` per capability | [src/kazsocial/modules/effects/options.py](../src/kazsocial/modules/effects/options.py) |
| `settings.py` | settings this module owns | [src/kazsocial/modules/conversations/settings.py](../src/kazsocial/modules/conversations/settings.py) |
| `events.py` | event types | [src/kazsocial/modules/conversations/events.py](../src/kazsocial/modules/conversations/events.py) |
| `flags.py` | feature flags, when a flag is this module's | [src/kazsocial/modules/networks/x/flags.py](../src/kazsocial/modules/networks/x/flags.py) |
| `jobs.py` | `JOBS`, periodic work the runtime finds (developer guide, "Work of your own on a schedule") | [src/kazsocial/modules/conversations/jobs.py](../src/kazsocial/modules/conversations/jobs.py) |
| `adapters/` | one class per option that implements a port | [src/kazsocial/modules/effects/adapters/effects.py](../src/kazsocial/modules/effects/adapters/effects.py) |
| `services/` | work built from ports | [src/kazsocial/modules/effects/services/service.py](../src/kazsocial/modules/effects/services/service.py) |
| `migrations/` | `0001_name.sql` and so on | [src/kazsocial/modules/plugins/migrations/0001_plugins.sql](../src/kazsocial/modules/plugins/migrations/0001_plugins.sql) |

A file starts with a docstring, then `from __future__ import annotations`.
Lines are at most 110 characters (`long_lines` in
[src/kazsocial/options/gates.py](../src/kazsocial/options/gates.py),
`tests/test_gates.py`).

## Ports, records and ids

A port subclasses `Port` from [src/kazsocial/kernel/base.py](../src/kazsocial/kernel/base.py).
A method is `async`. It takes `ctx: Context` first, unless it is
`@tenantless`. The check for the platform ports is
`tests/test_platform_adapters.py`.

A typed id is a `NewType` of `UUID`, as `EffectId` is in the effects ports.
An outward method takes a `Permit` from
[src/kazsocial/kernel/permit.py](../src/kazsocial/kernel/permit.py) when
[src/kazsocial/modules/effects/permit.py](../src/kazsocial/modules/effects/permit.py)
says the kind needs one, and it returns `EffectResult`.

A record's first docstring line names its table. `XAccountRecord` names
`x_account_details`. `record_problems` checks the fields against the
columns (`tests/test_kernel_gates.py`).

A method marked `@pure` only computes from its inputs. A signature check,
a replay window, a handshake echo, parsing an inbound payload, `floors`,
`check`, `capabilities` and simple formatting are pure. A pure method may
answer while the option is still a stub. The check calls it with a fixture
and checks the result. It does not demand `NotWired`.

A method that would reach the platform is not pure. A stub raises
`NotWired` from it and does not send before raising. `Status.WIRED` means
the option does its work. The check still builds the class and runs the
same behaviour tests. It does not skip a wired adapter, and it does not
demand `NotWired` from a method that returns.

## Migrations

A tenant table has `tenant_id uuid not null`, row-level security enabled
and forced, and one tenant policy. `table_problems` checks this.
A table has `created_at` and `updated_at`, the second kept by a trigger that
runs `kazsocial_touch_updated_at()`, and a primary key.
A global table is listed in the manifest and has no `tenant_id`; `tenants`,
whose rows are the organisations, is the only one that names a tenant.

A network module that stores a copy of content clears it from a trigger
on `conv_network_deletions`. The trigger listens for
`update of kind, lifted_at`, as
[src/kazsocial/modules/networks/x/migrations/0002_x_content.sql](../src/kazsocial/modules/networks/x/migrations/0002_x_content.sql)
does. `kazsocial.testing.network` refuses a trigger that listens for
`lifted_at` alone. A private kind is a row of `conv_private_kinds`.

A column that can hold a person's words, or text made from them, is cleared
on deletion, expiry and opt-out. The network's deletion is the trigger above.
When a hold is released, the next expiry run updates
`derived_swept_releases` on `conv_interactions` and `conv_people`: clear again
on `update of` that column. The other causes mark `conv_interactions.source_erased_at` and
`conv_drafts.source_erased_at`; a trigger on `update of` that column clears
the module's copy. Ask `kazsocial_legal_hold_keeps` first, except for a network
deletion. Every text column of a built-in module has its decision in
[tests/text_columns.toml](../tests/text_columns.toml).

## Options, floors, held ids, public actions

An option id is stable, dotted, and under the module's prefix. The title
is English and Arabic. The anchor is `py:`, `table:` or `xop:`.
`xop:` names an operation in
[src/kazsocial/modules/networks/x/adapters/operations.json](../src/kazsocial/modules/networks/x/adapters/operations.json).

A floor is a `FLOORS` entry. No profile, setting or organisation can turn
it off. A held id is a `HELD` entry and stays off. A public action is a
`PUBLIC_ACTIONS` entry. These are not `profile_options` rows.
`tests/test_profiles.py` holds the rules after install, and the database
refuses the write as well.

A profile file is `profiles.<id>.toml` in the module that ships it.
See [src/kazsocial/modules/profiles/profiles/profiles.personal.toml](../src/kazsocial/modules/profiles/profiles/profiles.personal.toml).

## Settings

A setting is declared in `settings.py`: an id under the module's prefix, a
title in English and Arabic, and, where they apply, `minimum`, `maximum`,
`value_type`, `choices`, `default` and `shared`. A limit comes from the
platform's page. It is not invented.

Code reads an organisation's applied value through `SettingReader`
([src/kazsocial/modules/profiles/ports.py](../src/kazsocial/modules/profiles/ports.py)),
never from `tenant_settings`. An adapter finds its own in `config["settings"]`.
A module reads its own settings. It reads another module's only when that
declaration says `shared=True` and the reader's module requires the owner.
Share a setting only when reading it cannot loosen anything or expose a
person. A failed read, a value outside its declaration and a missing reader
refuse. `NetworkPort.check` may await the reader.

## Adapters and third-party packages

Only an adapter imports a package outside the standard library, and only
inside the method that needs it. An SDK is listed in `SDK_HOMES` in
[src/kazsocial/options/gates.py](../src/kazsocial/options/gates.py) and in the
module's `sdk_homes`. `sdk_problems` checks both
(`tests/test_kernel_gates.py`).

## A new network

Implement `NetworkPort` from
[src/kazsocial/modules/conversations/ports.py](../src/kazsocial/modules/conversations/ports.py)
in `adapters/`, not in `ports.py`. A platform-only call is the network's
own port, and it takes a `Permit`. Read that platform's terms and record
them before writing the module. `kazsocial.testing.network` is the check.
A lower module does not use the platform's name
(`tests/test_no_x_names_below_networks.py`).

## Gates

`tests/test_gates.py` checks the catalogue, the layers and the schema
against this document's data model. `tests/test_kernel_gates.py` checks
the module rules. When a gate fails, fix the code. Do not edit the gate
to make it pass.
