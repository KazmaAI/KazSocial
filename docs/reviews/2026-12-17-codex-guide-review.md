# Codex review of the developer guide, 17 Dec 2026

Read-only review by Codex (codex-cli 0.177.4) of docs/10, templates/, scripts/new_module.py and src/kazsocial/testing at d788a5e, without reading examples/. Kept as the record. Paths are relative to the repository root.

I reviewed both guides, both starters, the generator, the checker and the relevant runtime code. I also ran isolated, in-memory checks with Python bytecode generation disabled. I did not run Docker, install anything, write files, access the internet or read `examples/`.

**37 findings, ranked by impact.** Each finding carries its category.

For brevity, these references are relative to the repository root.

| Abbreviation | Path |
|---|---|
| EN | `docs/10-developer-guide.md` |
| AR | `docs/10-developer-guide.ar.md` |
| N | `templates/network/kazsocial_place_network/` |
| C | `templates/channel/kazsocial_place_channel/` |
| K | `src/kazsocial/kernel/` |
| M | `src/kazsocial/modules/` |
| T | `src/kazsocial/testing/` |
| O | `src/kazsocial/options/` |
| GEN | `scripts/new_module.py` |

## Critical — prevents a working integration or compromises its safeguards

1. **Missing — How an installed adapter becomes operational.** EN:27–33,503–511. Entry-point discovery registers declarations. Nothing shown constructs the adapter, supplies its dependencies or connects it to a running agent. `kazsocial.start` returns registries, modules and migrations. `FlowService` and `Governor` receive their network through their constructors. An outside developer needs a documented composition and dispatch mechanism.
   
   Evidence — `src/kazsocial/__init__.py:35–72`, `K/loader.py:65–82`, `M/flows/services/loop.py:40–53`, `M/governor/services/decide.py:63–85`.

2. **Wrong — The guide and checker prescribe the wrong return type for `floors`.** EN:562 says “Return one `FloorVerdict` per id in `FLOORS` from `floors` and `check`.” `NetworkPort.floors` returns `tuple[NetworkFloor, ...]`. Only `check` returns verdicts. The starter implements the wrong contract, and the checker rejects the correct one while the option is a stub.

   Evidence — `M/conversations/ports.py:435–443,803–809`, `N/adapters/network.py:97–100`, `O/gates.py:241–260`.

3. **Wrong — Declaring a new action does not dispatch it.** EN:176–178 says “Perform it the same way as publish: KazSocial issues the permit and journals the call.” The working flow explicitly dispatches `conversations.reply` and `conversations.send_private`. There is no corresponding dispatch for a newly declared like, follow or publish action.

   Evidence — `M/flows/services/loop.py:125–136,221–224,347–388`, `K/registry.py:53–72`.

4. **Wrong — The governor permits missing floor verdicts.** EN:486–492 says “A missing answer refuses” and “An empty tuple is an answer only when `FLOORS` is empty.” The governor iterates whatever it receives. An empty tuple passes this step regardless of declared floors. Missing and duplicate IDs are never compared with the registry. Conversely, the checker rejects networks with zero floors.

   Evidence — `M/governor/services/decide.py:164–180`, `T/network.py:61–64`.

5. **Template fault — Both adapters can perform HTTP before raising `NotWired`.** EN:249–253 describes platform methods as stubs. Both starters call the supplied HTTP client and subsequently raise `NotWired`. Their tests expressly require that behaviour. Replacing the sample URL with a real endpoint could produce an outward action followed by an apparent failure.

   Evidence — `N/adapters/network.py:31–44`, `C/adapters/channel.py:26–37`, `templates/network/tests/test_module.py:49–67`, `templates/channel/tests/test_module.py:29–47`.

6. **Template fault / Unenforced — Any non-null object passes the permit example.** EN:461–476 and `N/checks.py:66–81` accept `object()` as permission. `publish` discards the account ID. The real contract requires checking tenant, action, network, account and expiry. The checker neither validates that behaviour nor invokes the existing permit-construction gate.

   Evidence — `K/permit.py:52–55`, `M/conversations/ports.py:794–796`, `M/networks/x/adapters/network.py:176–180`, `T/support.py:52–67`, `K/gates.py:656–670`.

7. **Template fault — The network floor allows every well-formed proposal.** `N/adapters/network.py:67–71` grants every declared floor whenever the argument is a `ProposedAction`. Adding real floor declarations alone therefore creates unconditional allowances. The starter test reinforces this behaviour. Missing rule data should deny the action.

   Evidence — EN:165–170,486–495, `N/kinds.py:40–46`, `templates/network/tests/test_module.py:31–46`.

8. **Wrong — The production link store is unavailable.** EN:638–639 says “The production link store is `ChannelLinkStore`”. That is an abstract port. Its Postgres implementation raises `NotWired` throughout. The working approval desk implements linking separately, without using that port's attempt limit, group-code burning or expiry contract.

   Evidence — `M/channels/ports.py:888–911`, `M/channels/adapters/store_postgres.py:70–109`, `M/channels/services/desk.py:25–42,91–112`.

9. **Wrong — Staff approval processing still names Telegram.** EN:31–33 says “There is no central list to patch.” The approval desk hardcodes `channel.telegram` when creating and deciding approval cards. A Slack adapter supplied to it would record Telegram as the channel. Channel capabilities also remain a central mapping.

   Evidence — `M/channels/services/desk.py:146–148,165–171`, `M/channels/ports.py:41–63,381–383`, `M/channels/migrations/0001_channels.sql:315–322`.

10. **Missing — Installing a package and applying its profile are separate operations.** EN:503–520 omits `load_registered`, `apply_profile`, the tenant UUID, the SQL writer, `supplied`, and what happens when a tenant already has a profile. Applying a second profile normally fails. Reset replaces existing module and option choices, and is therefore consequential.

    Evidence — `M/profiles/services/profiles.py:105–128,410–445,477–505`, `M/profiles/migrations/0004_rule_install.sql:280–339`.

11. **Template fault — The network profile cannot independently support the documented working flow.** It enables the network and publish option, with no governor, flow, agent or model configuration. On a fresh tenant, absent circuit defaults and public-approval settings cause governor refusals. The guide needs a working profile composition or inheritance example.

    Evidence — `N/profiles/place.profile.toml:6–16`, `N/module.toml:7`, `M/governor/services/decide.py:197–213,405–417`, `M/profiles/profiles/profiles.personal.toml:11–42`.

12. **Missing — Secret resolution and tenant routing.** EN:255–286,358–359 gives no usable path from a webhook or vault reference to a verified tenant-bound call. The reference format requires a UUID. `SecretStorePort.resolve(ctx, ref)` returns a `SecretValue`, while the approval desk expects an injected object with `await reveal(ref)`. The built-in vault and tenant-route adapters are stubs.

    Evidence — `M/security/ports.py:68–100,360–369`, `M/security/adapters/vault.py:10–23`, `M/storage/adapters/tenant_routes.py:11–24`, `M/channels/services/desk.py:44–56`.

## High — produces failing packages, misleading checks or unsafe assumptions

13. **Template fault — Both starters fail on first import inside a running event loop.** Their adapters import `http_call.py`, which executes `demo_http()` at import time. That calls `asyncio.run()`. I reproduced `RuntimeError: asyncio.run() cannot be called from a running event loop` for both starters.

    Evidence — `N/adapters/network.py:11–12`, `C/adapters/channel.py:9–10`, both `http_call.py:31–41`.

14. **Wrong / Unenforced — The checker accepts unwired decisions.** EN:492–493 says “These two methods, and `capabilities`, do not raise `NotWired`.” The exception handler accepts `NotWired` with the adapter's option ID before reaching decision validation. I reproduced a clean contract result with both `floors` and `check` raising `NotWired`.

    Evidence — `O/gates.py:287–302`, `T/support.py:160–165`.

15. **Missing / Unenforced — There is no documented transition from stub to wired.** EN:248–253,701–703 omits `Status.WIRED`. Options default to `STUB`. Once marked wired, the checker skips construction and behavioural validation entirely. I verified that a wired adapter with `check = None` passed the Python contract checks.

    Evidence — `K/options.py:16–18,35–39`, `O/gates.py:269–278`, `T/support.py:145–156`.

16. **Wrong — The suggested contact address cannot be installed.** EN:165–168 says “Plain text the organisation types, such as a monitored contact address, is a tenant setting.” Profile SQL generation accepts only `[A-Za-z0-9_.]+`. An email containing `@`, Arabic text, spaces and hyphens fail. The profile checker never exercises that serialization.

    Evidence — `M/profiles/services/profiles.py:28,458–474,575–589`, `T/profiles.py:141–157`.

17. **Template fault — The two documented packages conflict.** EN:64–65 generates both modules under `river.` and both register `river.profile`. Installing them together causes overlapping-prefix and duplicate-profile errors. I confirmed both errors using the original starter declarations. The guide must identify the commands as alternatives or use independent prefixes.

    Evidence — both `module.toml:8`, both `profiles.py:12–14`, `K/registry.py:145–153,181–184`.

18. **Wrong — A named check does not compare against every installed plugin.** EN:443 says “The check refuses a uuid another installed module already inserts.” With a module ID argument, the checker removes every other plugin before building `installed`. UUID collisions, registry overlaps and dependencies involving those plugins can be missed or misreported.

    Evidence — `T/check.py:740–765`, `T/network.py:104–113`.

19. **Template/check fault — Checking multiple networks can fail on shared test data.** The deletion proof reuses two fixed tombstone UUIDs, one account and the same external IDs for every network. It never removes those rows between proofs. The second network encounters existing primary or unique keys.

    Evidence — `T/check.py:637–647,706–708`, `T/deletion.py:15–16,88–101`, `M/conversations/migrations/0001_conversations.sql:728–743`.

20. **Missing — The database check imposes an undocumented schema.** Every network must have a table with a column literally named `body`. Every table must accept the checker's synthetic values. Required timestamps, arbitrary foreign keys, constrained integers and other legitimate columns can break this fixture. Networks that keep no content copy also fail.

    Evidence — `T/check.py:509–557,707–720`, `T/deletion.py:19–30,85–87`. Compare `M/networks/instagram/migrations/0001_account.sql:31–47`.

21. **Unenforced — The deletion proof misses destructive and ineffective triggers.** EN:416–438 requires correct insert, kind-update, lift and object-specific behaviour. The proof never asserts the initial insert cleared anything. It creates no unrelated control row, tests no person deletion and accepts an empty result set. A trigger that deletes every stored row can satisfy its `any(...)` assertions.

    Evidence — `T/deletion.py:33–44,85–104`, `T/network.py:52–58`.

22. **Template fault — Deleted content can return.** The network trigger clears existing notes, but nothing prevents later insertion or rewriting of text for an active tombstone. It also ignores `subject`, so a person and a content object sharing an external ID are indistinguishable. The checker itself repopulates text after deletion.

    Evidence — `N/migrations/0001_notes.sql:5–14,31–45`, `T/deletion.py:88–101`, `M/conversations/migrations/0001_conversations.sql:497–520,771–785`.

23. **Unenforced — Row security is tested only for reads.** EN:405–407 requires a tenant policy. The checker inserts as Postgres and grants the probe role only `SELECT`. A correct read policy combined with an overly permissive write policy passes. Quoted or schema-qualified table definitions can also escape the table parser.

    Evidence — `T/check.py:574–604,707–721`, `K/sql.py:15–16,30–39`, `K/gates.py:300–311`.

24. **Wrong / Unenforced — The checker does not guarantee isolation from live networks.** EN:537 says “No live network is called.” It imports plugin Python files and invokes adapter methods without network isolation. It does not invoke SDK, socket or permit enforcement. Nor does it exercise webhook secrets, journal use, simulators, consent, one-time codes or secret handling.

    Evidence — `T/support.py:52–67,106–116,160–165`, `O/gates.py:279–302,432–444`, `K/gates.py:227–250,656–670`.

25. **Missing — The check command can destroy an existing Docker container.** EN:536–537 mentions cleanup but omits the unconditional `docker rm -f kazsocial-module-check` before starting. Running two checks concurrently can destroy the other's database. An unrelated container with that name is also removed.

    Evidence — `T/check.py:384–394,771–774`.

26. **Missing — Network intake has no worked end-to-end path.** EN:288–294 stops at `INTAKE` and `fetch_new`. It omits mapping `ReceivedInteraction` into stored `Interaction` records, resolving people and accounts, cursor persistence, duplicate handling and invoking matching flows. The Postgres `add_interaction` method is unwired. `advance_intake` is implemented.

    Evidence — `M/conversations/ports.py:475–500,774–784`, `M/conversations/adapters/postgres.py:102–103,178–192`, `M/conversations/adapters/store_sql.py:402–432`, `M/flows/services/loop.py:79–115`.

27. **Missing — Private sends need additional enforcement and correct addressing.** EN:233–236 describes reply windows without explaining who checks them. The shared SQL functions exist, but the working send path does not call them. It also passes `person.external_user_id` into a parameter named `conversation_external_id`. Those identifiers can differ on a new platform.

    Evidence — `M/conversations/migrations/0001_conversations.sql:169–204`, `M/flows/services/loop.py:368–376`, `M/conversations/ports.py:868–872`.

28. **Wrong / Unclear — Reconciliation has incompatible descriptions.** EN:239–240 allows `unknown`. EN:456–457 says “`reconcile`, which returns done or refused.” One reading requires a definitive answer. The other permits continuing uncertainty. The working X adapter returns `UNKNOWN` when unresolved. The journal service additionally expects `Reconciliation`, requiring a conversion the guide omits.

    Evidence — `M/networks/x/adapters/network.py:153–163`, `M/effects/services/service.py:74–77,127–137`, `M/effects/ports.py:85–93`.

29. **Template fault — Reply visibility and advertised capabilities disagree.** `N/options.py:31–33` says “NetworkPort.reply. Not a public action.” The port explicitly defines it as a public reply. The starter also advertises private messages and deletion without declaring corresponding platform-specific sending and deletion action IDs. The shared action IDs and platform-specific IDs need a clear mapping.

    Evidence — `N/kinds.py:26–38`, `N/adapters/network.py:54–65`, `M/conversations/ports.py:860–878`, `M/conversations/kinds.py:23–44`.

## Significant — allows broken modules through or leaves developers guessing

30. **Unenforced — Channel-specific restrictions are incomplete.** EN:583–587 prohibits network declarations, interaction kinds and floors. The channel checker examines none of those registries. I added all three in memory and received no contract or profile problems. An adapter implementing both ports is classified as a network, bypassing the channel rejection.

    Evidence — `T/channel.py:33–46`, `T/check.py:299–322`.

31. **Unenforced — Several documented structural rules are skipped.** The command can accept incorrect layers, incompatible kernel ranges, fabricated frozen fingerprints and decisions, nonexistent option anchors, missing record annotations and synchronous methods. It also fails to compare `capabilities.extras["intake"]` with `INTAKE`.

    | Rule | Guide | Where to check |
    |---|---|---|
    | Layer, dependencies, kernel compatibility | EN:115–118,652–654 | `K/gates.py:165–188` |
    | Frozen contract | EN:656–661 | `K/gates.py:611–650` |
    | Option ownership and anchors | EN:155–157 | `O/registry.py:33–48`, `O/anchors.py:68–100` |
    | Missing or nonexistent record table | EN:243–244 | `K/gates.py:542–545,581–606` |
    | Async methods and full signatures | EN:194–215 | `T/support.py:140–157`, `O/gates.py:175–189` |
    | Intake agreement | EN:288–292 | `T/network.py:84–94`, `O/gates.py:246–249` |

    The shared check's actual coverage is visible at `T/support.py:52–67`.

32. **Unenforced — Profile validation does not establish usability.** EN:505–520 requires enabling the module and applicable actions while omitting floors, held IDs and tables. The checker accepts no profile at all, a profile enabling nothing, floors in `options_on`, table options and an omitted version. An empty version subsequently fails application. It also never verifies platform-term sources or dates.

    Evidence — `T/profiles.py:48–53,118–157,285–305`, `M/profiles/services/profiles.py:492–494`, `T/network.py:59–69`.

33. **Template faults — The generator accepts inputs that produce broken output.** I reproduced the first three cases by rewriting the starter contents in memory.

    | Input | Result |
    |---|---|
    | `network network` | Generates duplicate `NetworkPort` bases |
    | `a__b` or `river_` | Generates an invalid manifest table prefix |
    | Arabic title containing `"` | Generates invalid Python and TOML |
    | `place` | Retains the sample platform name |
    | Arabic title containing `Place` or `place` | Can rewrite the supplied title itself |

    The generator also copies caches and other files indiscriminately, then reads every file as UTF-8. A compiled `.pyc` in a starter can interrupt generation and leave a partial destination.

    Evidence — `GEN:20–25,33–56,63–90`, `N/adapters/network.py:8–17`, `K/manifest.py:27–30,148–150`.

34. **Template faults — Channel method defaults and one-time codes.** `C/adapters/channel.py:39` requires `text` for `acknowledge`, although the port defaults it to `None`. The checker compares parameter names only. The simulator always issues `"one-time"`, so issuing a second member's code overwrites the first member's link and reissuing revives a spent code.

    Evidence — `M/channels/ports.py:788–792,891–911`, `T/support.py:153–156`, `C/simulator.py:17–28`.

35. **Missing — Reproducible installation, migration and publication instructions.** EN:75–108,522–576,641–661 omits several necessary details.

    - Python 3.12 or newer and a separate pytest installation. The shown installs do not request the test extra.
    - Installing and checking `river-channel`, with the actual environment interpreter.
    - An explicit starter test command. Repository pytest discovery defaults to `tests`.
    - Sequential `0001_name.sql` migration filenames and the prohibition on changing applied migrations.
    - Building a wheel, checking its packaged manifest, SQL and profiles, and testing a clean non-editable installation.
    - The distinction between KazSocial's distribution version `0.0.0` and kernel version `0.1.0`. The guide calls `kernel` the range of KazSocial itself.

    Evidence — `pyproject.toml:5–28`, both starter `pyproject.toml:5–19`, `K/gates.py:314–324`, `M/storage/services/migrations.py:102–113`, `K/versions.py:15–19`, `K/loader.py:65–81`.

36. **Unclear — Four instructions have competing readings.**

    | Guide sentence | Two readings and actual behaviour |
    |---|---|
    | “A profile that lists it is refused.” EN:41–42 | Any mention of a held ID, or enabling it only. A held option can appear in `options_off`. `T/profiles.py:118–133`. |
    | “An outside package is not scanned by KazSocial's import gate.” EN:648 | No import inspection, or exemption from the repository SDK gate. The checker still scans imports between modules. `T/support.py:60–64`, `K/gates.py:197–221`. |
    | “Keeping private text needs a consent record.” EN:447 | Every temporary write, or continued retention. The shared database permits bounded temporary storage with a valid expiry. The Postgres cleanup methods remain stubs. `M/conversations/migrations/0001_conversations.sql:548–578`, `M/conversations/adapters/postgres.py:183–187`. |
    | “The starter raises `NotWired` when the header is absent.” EN:281–283 | Both starters, or the network starter only. The channel method takes a separate secret and tests its value without looking for a header. `N/adapters/network.py:22–29`, `C/adapters/channel.py:18–24`. |

    Also, the supposedly complete tombstone column list at EN:426–429 omits `created_at` and `updated_at`. See `M/conversations/migrations/0001_conversations.sql:728–741`.

37. **English/Arabic differences.** The runnable code blocks match exactly. I found these differences in the surrounding instructions.

    | English | Arabic | Difference |
    |---|---|---|
    | EN:21 “manifests” | AR:19 «البيانات» | Says data instead of manifests. Use «ملفات البيان». |
    | EN:155 `Option` | AR:145 «خيار» | Drops the literal Python class name. |
    | EN:219 “headers and the fields after body have defaults” | AR:206–207 «الحقول من headers فما بعد body» | Ambiguous about `body`. In fact `body` also defaults to `None`. `M/security/ports.py:194–209`. |
    | EN:243–244 “double backticks” | AR:229 «علامتي اقتباس مزدوجتين» | Instructs developers to use double quotation marks. The parser requires two backticks on each side. `K/gates.py:45,542–545`. |
    | EN:695 “for a channel, declare none” | AR:655 «لا تعلن شيئا للقناة» | The Arabic can mean declare nothing whatsoever for a channel. Specify that the prohibition concerns network IDs. |

    The checker's Arabic diagnostics are also incomplete. Unrecognized problems fall back to «راجع السطر الإنجليزي», requiring the developer to read English, despite EN:550–552 and AR:517–519. See `T/check.py:278–288`.

## The five changes that would remove the most gaps

1. **Document and implement an end-to-end external module integration path.** Cover adapter construction, dependency injection, account connection, tenant routing, intake, action dispatch, channel approvals and profile application. Demonstrate it using an installed wheel without core edits.

2. **Make the ports, starters, runtime and checker agree.** Resolve `NetworkFloor` versus `FloorVerdict`, enforce complete verdict coverage, document wired status, validate permits and distinguish network reconciliation from journal reconciliation.

3. **Strengthen the checker and isolate its execution.** Run the applicable existing gates, test wired behaviour with fake dependencies, validate all installed-plugin conflicts, test row writes and deletion isolation, and use unique disposable database fixtures.

4. **Make both starters safe and independently installable.** Remove import-time demonstrations and HTTP from stubs, deny unimplemented floors, fix channel signatures and simulator codes, validate generator inputs, and give the two examples distinct namespaces.

5. **Publish matching English and Arabic walkthroughs with executable acceptance tests.** Cover prerequisites, package generation, testing, migration upgrades, profile composition, secret resolution, wheel contents and clean-environment installation. Include the actual limitations of currently unwired framework services.