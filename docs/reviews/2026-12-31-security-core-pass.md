# Security core pass — 31 Dec 2026 / 1 Jan 2027

First-pass read-only security audit of the KazSocial security core and the
highest-risk boundaries. Requested starting point:
`src/kazsocial/modules/security/adapters/websocket.py`.

- **Method:** source and migration reading only. No source was modified, no
  tests were run, no Docker/Git/network commands were used. Line numbers refer
  to the working tree at audit time (branch `fix-rest2`, per
  `docs/09-progress.md`; the tree was not independently verified with git).
- **Scope:** the seven areas in the task brief — WebSocket client; secret
  management; outbound transport/SSRF; effect/permit boundary; Postgres
  tenant isolation; auth/API authorization; webhook verification.
- **Threat model used throughout:** (a) unauthenticated external attacker
  (web/API/webhook surface), (b) authenticated member / malicious tenant
  administrator, (c) compromised worker or network adapter, (d) malicious or
  compromised remote platform endpoint.

## Summary

| Severity | Count |
|---|---:|
| Critical | 0 |
| High | 0 |
| Medium | 0 |
| Low | 6 |
| Informational | 2 |

No currently reachable Critical/High/Medium vulnerability was found in the
scoped code. The core boundaries are implemented with unusual care: tenant
GUC binding and connection reset are correct, the permit/journal/stop-switch
ordering is correct and enforced in the service (the prior review's High
"journal does not enforce its declared permit requirement",
`docs/reviews/2026-12-19-codex-third-review.md` #9, is fixed in the current
tree at `effects/services/service.py:183`), webhooks verify before parsing or
acting, secrets are envelope-encrypted and never printed, and outbound HTTP is
pinned to checked addresses with TLS verification.

The findings below are hardening items and latent weaknesses. The most
important is **SEC-01**: the WebSocket client has no read deadline after the
handshake, but it currently has **no production caller**, so it is latent
rather than exploitable today.

### Critical / High findings

None.

### Low / Informational findings

| Id | Severity | Area | Title |
|---|---|---|---|
| SEC-01 | Low (latent Medium) | WebSocket | No post-handshake read/idle deadline; a silent peer hangs `receive()` forever |
| SEC-02 | Low | WebSocket | Control frames are not validated per RFC 6455 (size/fragmentation) |
| SEC-03 | Low | Effects/permit | Permit-free effect kinds are selected by broad name prefixes |
| SEC-04 | Low | Auth/rate limit | Only the in-process rate limiter is wired; shared limiter is a stub |
| SEC-05 | Low | Secrets | Master-key file is read without owner/mode/ACL verification |
| SEC-06 | Low | Database role | Runtime role password is embedded in `CREATE/ALTER ROLE` SQL text |
| SEC-07 | Info | Webhooks | X app-id registration oracle on the network webhook route |
| SEC-08 | Info | Logging | Log redaction masks URL/path token shapes, not arbitrary bare secrets |

---

## Findings

### SEC-01 — Low (latent Medium): WebSocket reads have no deadline after the handshake

**Files:**
`src/kazsocial/modules/security/adapters/websocket.py:48-58` (`_exactly`),
`websocket.py:96-124` (`receive`);
`src/kazsocial/modules/security/adapters/http.py:369-400` (`_open_socket`).

**Evidence**

```python
# websocket.py:48-58
async def _exactly(self, size: int) -> bytes:
    while len(self._buffer) < size:
        try:
            part = await self._raw.read(65536, timeout=None)
```

The handshake runs inside `async with asyncio.timeout(request.timeout_s)`
(`http.py:369`), but the block returns the open `Socket` at `http.py:395-400`,
which exits that deadline context. Every later frame read passes
`timeout=None`, and `Socket.receive()` has no timeout of its own.

**Scenario.** A peer that completes the 101 handshake and then sends nothing
(or sends one byte per keep-alive interval) parks the calling task in
`_exactly` indefinitely. When socket-mode adapters (e.g. a future Slack/Discord
gateway) are wired, a platform-side fault, a malicious endpoint reached via a
tenant-configured private address, or a deliberately slow peer can leak one
task and one live connection per socket. The rest of the worker is isolated
per organisation, so this is not a cross-tenant issue; it is a local
resource-exhaustion/hang issue.

**Current reachability (why this is Low, not Medium).** A repository-wide
search shows `Socket`/`SocketPort.socket` has **no production caller**: the
only references are the port (`security/ports.py:1141,1164`), the adapter,
`http._open_socket`, and the test double `testing/streams.py`. No module calls
`http.socket(...)` today. The weakness becomes Medium when a long-lived
socket adapter is enabled.

**Additional cleanup note.** If a caller constructs a `Socket` and drops it
without `await close()`, the owned `httpx.Response`/`AsyncClient`
(`closers=(response, client)`, `http.py:395-398`) is not closed by a
finalizer. The class relies on well-behaved callers.

**Suggested fix**

- Add an idle/read deadline to the socket itself (constructor parameter,
  e.g. `idle_timeout_s`), wrapping each frame read in `asyncio.timeout(...)`
  and closing the socket on expiry; or pass a real timeout to
  `self._raw.read(...)` and map timeout to a closed socket.
- Enforce a maximum total connection lifetime and/or maximum frame count for
  long-lived gateways, with reconnect/backoff owned by the adapter.
- Consider an `aclose`/finalizer safety net for the owned client.

---

### SEC-02 — Low: WebSocket control frames are not validated per RFC 6455

**File:** `src/kazsocial/modules/security/adapters/websocket.py:60-72, 100-108`.

**Evidence**

```python
# websocket.py:67-72
# A server masks nothing and sets no extension bit.
if first & 0x70 or second & 0x80:
    raise _broken()
if length > self._max:
    raise _broken("The message is too large. ...")
return bool(first & 0x80), first & 0x0F, await self._exactly(length)
```

```python
# websocket.py:104-105
if opcode == 0x9:
    await self._write(0xA, payload[:125])
```

**Problem.** RFC 6455 §5.5 requires control frames (opcodes `0x8`–`0xA`) to
(a) not be fragmented (FIN must be set) and (b) carry at most 125 payload
bytes. The parser applies the same `_max` bound to every frame, so it will
read and buffer a ping/close/pong payload of up to `_max` bytes (the outbound
default is 10 MiB, `security/ports.py:254`), and it answers a ping with only
the first 125 bytes while discarding the rest. Fragmented control frames are
also processed rather than rejected.

**Scenario.** A malicious or buggy server sends repeated ping frames with
multi-megabyte payloads. The client does the inbound read/buffering work and
then emits tiny pongs; this is inbound bandwidth/memory consumption only,
bounded per frame by `_max`, with no outbound amplification. It cannot overflow
memory (the declared length is checked before `_exactly(length)` at
`websocket.py:70-72`).

**Suggested fix.** In `_frame` (or before dispatch), for opcodes `0x8, 0x9,
0xA` require `last is True` and `length <= 125` (a close body of 0 or ≥2 bytes
is already handled), and raise `_broken()` otherwise. Optionally cap the number
of fragments per message and the number of buffered frames.

**What is already correct in the parser (do not re-report):**

- Client frames are masked with fresh `os.urandom(4)` per frame
  (`websocket.py:82-83`); server frames must be unmasked and have zero RSV bits
  (`websocket.py:68`).
- A declared 64-bit length is range-checked **before** the payload read, so a
  huge declared length cannot drive an allocation (`websocket.py:63-72`).
- Fragmentation state is validated: a continuation without an open message and
  a new data opcode mid-fragment both raise (`websocket.py:109-110`);
  cumulative message size is re-checked across fragments
  (`websocket.py:113-115`).
- Ping/pong/close are handled ahead of data-frame fragmentation checks, so
  control frames may legally interleave a fragmented message.
- Close is idempotent and closes the raw stream plus the owned response/client
  with bounded 5 s closes (`websocket.py:126-140`).

---

### SEC-03 — Low (defence-in-depth): permit-free effect kinds are chosen by broad name prefixes

**Files:** `src/kazsocial/modules/effects/permit.py:10-14`;
enforced at `src/kazsocial/modules/effects/services/service.py:183-188`.

**Evidence**

```python
# effects/permit.py:10
_WITHOUT_PERMIT = ("channel.", "channels.", "notify.", "notification.", "webhook.")

def needs_permit(kind: str) -> bool:
    return not kind.startswith(_WITHOUT_PERMIT)
```

```python
# effects/services/service.py:183
if needs_permit(intent.kind) and not _bound_permit(ctx, intent, permit):
    raise PolicyRefused(..., policy_id="effects.permit")
```

**Why this is not currently a hole.** Every effect still passes through the
same `EffectService.perform`: the stop switch is evaluated first
(`service.py:175-182`), the journal row is the idempotency claim
(`service.py:189`), and unknown outcomes are never retried. The prefixes
correspond to staff/chat-app/notification actions that the design explicitly
exempts from the governor's content-bound permit (module docstring,
`kernel/permit.py:11-13`). The only `channel.*` network-facing calls found are
chat-app bot actions (`channel.send`, `channel.disconnect` —
`channels/services/service.py:135,215`), which have their own
`channel.manage`/link/approval gates, and staff notifications/cards.

**Residual risk.** The exemption is a *naming convention*, not an explicit
registry. A future outward network write whose `kind` happens to start with
`channel.`/`webhook.` (or a renamed kind) would silently skip the exact
tenant/action/account/draft/digest permit binding in `_bound_permit`
(`service.py:54-89`), while retaining only the stop switch and journal.

**Suggested fix.** Replace prefix matching with an explicit, registered set of
permit-exempt kinds (or an explicit `permit_required=False` decision recorded
on the intent at the call site), and add a gate test asserting that every
adapter method which performs a network write is reached only by a kind that
requires a permit.

---

### SEC-04 — Low: the only wired rate limiter is per-process; the shared limiter is a stub

**Files:** `src/kazsocial/modules/security/adapters/rate_limit.py:26-73`
(`InProcessRateLimiter`), `:76-97` (`RedisRateLimiter` raises `NotWired`);
wired at `src/kazsocial/composition/commands.py:465`
(`limiter = InProcessRateLimiter({})`).

**Evidence.** The API applies an anonymous per-IP bucket before body processing
(`api/http.py:415-416`, `limit*2`), and a per-credential bucket after
authentication (`api/http.py:448-450`). Sign-in additionally applies
per-address and per-account rules
(`identity/services/sign_in.py:145-151`). All of these are local sliding
windows.

**Scenario.** In a multi-process or multi-replica deployment, every process
gets its own full quota, so effective limits scale with worker count. An
attacker who can spread requests across replicas gets proportionally more
password guesses and API calls.

**Mitigations already present.** Targeted password guessing against an
existing account is independently stopped by the **persistent database
lockout**: failures are counted atomically
(`identity/migrations/0002_sign_in.sql:72-95`), the service refuses at
`_LOCK_AFTER = 10` within 15 minutes (`sign_in.py:58-59,153-155`), and session
creation re-checks the locked user (`0002_sign_in.sql:334`). API keys are
256-bit random secrets, so online key guessing is not realistic. The
single-process Docker/desktop deployment described in the progress docs is
unaffected.

**Suggested fix.** Before any horizontal scaling, wire the Redis/Postgres
shared limiter (the port and rule shape already exist), or document the
single-process assumption and put a limiting reverse proxy in front.

---

### SEC-05 — Low: the local master-key file is read without owner/mode/ACL checks

**File:** `src/kazsocial/modules/security/adapters/kms_local.py:77-107`;
path supplied from configuration at
`composition/commands.py:243-246` and `composition/privacy.py:144-145`.

**Evidence**

```python
# kms_local.py:89-92
raw = await asyncio.wait_for(
    asyncio.shield(asyncio.wrap_future(_file_bytes(str(named)))),
    self._READ_DEADLINE_S,
)
```

The file bytes are accepted as long as they are exactly 32 bytes after at most
one trailing newline (`kms_local.py:97-106`). There is no check of POSIX mode
(`0600`), ownership, or Windows ACL. The same adapter also accepts an inline
`config["master_key"]` bytes value (`kms_local.py:78-80`), intended for tests.

**Scenario.** On a shared host with a permissive umask, a world-readable key
file lets another local principal copy the master key and decrypt every
`vault_secrets` row from a database backup. This requires local access, so it
is not an external attack.

**Suggested fix.** When loading from a path, verify owner-only read/write
(POSIX `st_mode & 0o077 == 0` and owner == process uid; on Windows check the
file ACL grants only the service account), and refuse otherwise. Ensure the
inline `master_key` configuration can never be populated from a production
settings file or logged by a configuration dump.

**What is already correct.** The master key is never stored in the database
(`kms_local.py:57-70` docstring and implementation), data keys are fresh
per object and wrapped with AES-256-GCM under the master
(`cipher.py:34-37`, `kms_local.py:200-211`), wrap nonces are random
(`kms_local.py:125-126`), and unwrap refuses retired/destroyed keys
(`kms_local.py:231-234`).

---

### SEC-06 — Low: the runtime DB role password is sent as `ALTER/CREATE ROLE ... PASSWORD` SQL text

**File:** `src/kazsocial/composition/database_role.py:120,144-156`.

**Evidence**

```python
quoted = "'" + password.replace("'", "''") + "'"
...
f"{change} role {name} login password {quoted}{attributes}",
```

The password is correctly quote-escaped (so this is **not** SQL injection;
backslashes and NUL are also rejected at `database_role.py:116-119`), and the
caller suppresses the driver exception chain
(`database_role.py:157-163`, `raise ConfigError(...) from None`).

**Residual issue.** The cleartext runtime-role password is part of a SQL
statement. If the Postgres server runs with `log_statement = ddl/all`, or logs
statement text on error, the password can land in the database server log.
The application's own connection path does not have this problem: the DSN is
passed to the driver and connect errors are reduced to a fixed vocabulary
(`storage/adapters/postgres.py:209-251`, `_cause` at `:201-206`).

**Suggested fix.** Compute the SCRAM-SHA-256 verifier client-side and issue
`... PASSWORD '<scram-verifier>'` (still statement text, but no cleartext), or
document that role preparation runs with statement logging off and that logs
are access-controlled; rotate the runtime password after preparation if DDL
logging was on.

**Note on the role design itself (sound).** The runtime role is created
`NOSUPERUSER NOBYPASSRLS`, is refused if it owns tables or is a member of a
role that does, has no `CREATE` on schema/database, loses all rights on
`users/user_identities/user_credentials/user_sessions`, loses write on every
tenant-less shared table, and an explicit post-check
(`_still_narrow`, `database_role.py:36-94`) fails the whole transaction if any
of this is reached through role inheritance, default ACLs, views or foreign
tables. This is a strong least-privilege design.

---

### SEC-07 — Informational: X app-id registration oracle on the network webhook route

**Files:** `src/kazsocial/composition/commands.py:260-279`;
`src/kazsocial/api/handlers.py:846-857`.

**Behaviour.** `POST/GET /v1/hooks/networks/{subscription_key}` first asks
`deps.app_events` (the X handler). A UUID-shaped key is parsed as an X app id;
if the tenant route exists, signature verification runs and a bad signature
raises `PolicyRefused` (mapped to 4xx); if the app id is unknown, the X
handler returns `None` and the request falls through to the generic network
webhook, whose unknown-key answer is `401 refused`
(`runtime/services/webhooks.py:40,189-191`). The two responses are
distinguishable.

**Why this is Info only.** X app ids are not secrets (they appear in OAuth
flows), the route key for the *generic* network webhook is a 256-bit random
secret stored only as SHA-256 (`runtime/services/webhooks.py:91-97,159-164`),
and every X CRC/delivery is HMAC-verified with the app secret before any
state change (`networks/x/adapters/webhooks.py:296-306,322-368`). The oracle
only confirms "this app id is registered in this installation".

**Suggested fix.** Normalise the X path to the same `401` answer for
unknown app/route/signature, or perform generic route resolution first and
only branch to X after the route identifies the platform.

---

### SEC-08 — Informational: the log redactor masks URL/path token shapes, not arbitrary bare secrets

**Files:** `src/kazsocial/modules/security/adapters/http.py:72-103,140-154`;
`security/ports.py:202-244`.

**Behaviour.** The `_Redact` filter rewrites log message and args through
`redact_secrets` + `without_query`, which mask bot-token path segments,
long token-like path components, URL userinfo/query/fragment. `_scrub`
rewrites the URL on httpx exception objects and walks `__cause__`/`__context__`.

**Gap.** A bare credential passed as a normal log argument (not embedded in a
URL) would not match the path/token regexes and would be logged in clear.
This pass found **no current call site that logs a secret value**: the API
logs only method/route-template/status/request-id (`api/http.py:318`), the
effect service logs only exception type/file/line
(`effects/services/service.py:214-219`), X failures keep only the status code
(`networks/x/adapters/webhooks.py:466-476`), sign-in mail failures log only
the exception type (`identity/services/sign_in.py:249-252`), and
`SecretValue.__repr__` is masked (`security/ports.py:108-111`).

**Suggested fix.** Extend the filter with key-based masking for structured
fields named `authorization`, `token`, `secret`, `password`, `api_key`, and
add a lint/gate rule that forbids logging `SecretValue`/request headers/bodies
outside the redactor.

---

## Verified sound (traced end-to-end)

The next auditor should not need to re-derive these. Each item has code
evidence.

### 1. WebSocket handshake and frame safety

- The upgrade is accepted only on HTTP `101` **and** the exact
  `Sec-WebSocket-Accept` derived from the random 16-byte key
  (`http.py:389-394`; `websocket.py:22-28`).
- The handshake reuses the pinned transport: `verify=True`, `retries=0`,
  `trust_env=False`, no redirects, explicit timeout
  (`http.py:376-384`).
- The connection is pinned to one of the pre-verified addresses with the
  original `Host` and TLS SNI preserved (`http.py:232-240`). The installed
  httpcore honours the `sni_hostname` extension for **both** SNI and hostname
  verification (`httpcore/_async/connection.py:107,149-156` in the repo
  `.venv`), so rewriting the URL host to an IP does not disable or weaken
  certificate verification.
- Sockets are refused inside an active call guard and require a positive
  timeout (`http.py:359`).

### 2. Outbound HTTP / SSRF / DNS-rebinding / TLS

Note: `security/adapters/isolate.py` is **not** the production SSRF filter —
it is the test/check socket guard (its own docstring, `isolate.py:1-12`; used
only by `testing/check.py` and tests). The production SSRF surface is
`http.py`.

- Only `http`/`https`, no URL userinfo, and a resolvable host are accepted
  (`http.py:214-229`).
- **Every** resolved address is classified and all must pass; one bad address
  fails the whole verdict (`http.py:222-229`). Classification blocks
  loopback, link-local (which covers the entire `169.254.0.0/16` metadata
  range), the explicit cloud metadata addresses, RFC1918 unless
  `allow_private`, multicast/reserved, 6to4/Teredo/6to4-relay tunnels,
  non-global IPv6, and unwraps IPv4-mapped IPv6 before classification
  (`http.py:37-61,106-137`).
- DNS-rebinding TOCTOU is closed: the host is resolved and checked, then the
  socket connects to the literal checked IP via `_retarget`; no second
  resolution occurs (`http.py:232-240,289-292`).
- Redirects are not auto-followed by httpx (`follow_redirects=False`); the
  manual loop re-runs the full verdict on every hop, caps hops, strips the
  body on 301/302/303, and strips all non-plain headers (including
  `Authorization`/cookies) on cross-origin redirects
  (`http.py:482-541`, `_PLAIN_HEADERS` at `:63`).
- Response size is bounded both by declared `Content-Length` and by cumulative
  chunk count (`http.py:305-314`); the whole exchange has one deadline
  (`http.py:469-474`); a timeout after the request may have left is
  `DeliveryUnknown`, never "not started" (`http.py:471-474`).
- No ambient proxy or environment is trusted (`trust_env=False` on both
  transports), and TLS verification is on.
- The local-stream helper for auxiliary services independently resolves and
  requires loopback/private addresses and pins the connection
  (`http.py:182-196`).
- The XDK sync bridge does not bypass this: its mounted `requests` adapter
  constructs an `OutboundRequest` and runs it through
  `PinnedHttpClient.request` (`networks/x/adapters/client_xdk.py:467-502`),
  with `max_retries=0`, `trust_env=False`, redirects disabled
  (`client_xdk.py:507-512`), and the callguard context copied into the worker
  thread (`client_xdk.py:529`).

### 3. Secret management

- Vault values use envelope encryption: a fresh random 256-bit data key and a
  fresh 96-bit GCM nonce per sealed object (`cipher.py:34-37`); the data key
  is wrapped by the local master key (`kms_local.py:122-126`).
- GCM AAD binds `tenant:secret_ref:version` for vault rows
  (`vault.py:52-54,62-65`) and a separate prefix for ad-hoc sealed values
  (`vault.py:172-199`), so a ciphertext cannot be moved across tenant,
  reference or version.
- Reads are tenant-scoped in SQL and additionally RLS-protected; a missing
  row is a `ConfigError`, never an empty secret (`vault.py:85-124`).
- Previous secret versions are accepted during rotation but a destroyed
  version never falls back (`vault.py:126-170`); destroying a version blanks
  ciphertext/nonce/wrapped key (`vault.py:283-309`).
- Key creation/rotation is serialised per tenant+purpose with a transaction
  advisory lock (`kms_local.py:150-184`); rotation of a secret uses
  `SELECT ... FOR UPDATE` and version increment in one transaction
  (`vault.py:201-234`).
- `SecretValue` masks itself in `repr`/`str` (`security/ports.py:98-111`);
  `OutboundRequest` has a masking `repr` (`ports.py:270-277`).
- The database DSN is a `secret://` reference resolved in memory and handed
  only to psycopg (`postgres.py:209-251`); driver error text is reduced to a
  fixed cause vocabulary that never includes the connection string
  (`postgres.py:177-206`).
- `env.py` and `secret_scan.py` are explicit `NotWired` stubs (no ambient
  environment secret store is active).

### 4. Permit, journal and stop-switch boundary

- `EffectService.perform` order is exactly: reject an open caller
  transaction → ask the kill switch (an error asking the switch is treated as
  engaged, fail-closed) → validate the permit binding → insert the journal
  claim → run the action → record the outcome
  (`effects/services/service.py:171-226`).
- The permit binding compares tenant, action/kind, account target, network,
  content digest (empty digest on either side fails), validity window,
  interaction, draft id/version field by field — it is not parsed from the
  idempotency key (`service.py:54-89`).
- Production `Permit(...)` construction exists only in the governor
  (`governor/services/decide.py:411-424`); the only other constructor is the
  test factory, and the gate enforces this
  (`tests/test_kernel_gates.py:596-682`, `permit_problems`). Permits are
  immutable, timezone-aware and limited to 30 s
  (`kernel/permit.py:25,50-59`).
- The governor issues a permit only after the decision is ALLOW, the approval
  is claimed, no existing effect is running, and the approval still permits
  the send; permit lifetime is capped by the approval's database-clock expiry
  (`decide.py:335-404`).
- Network adapters re-check the permit themselves before writing:
  X (`networks/x/adapters/network.py:736-760`), WhatsApp
  (`whatsapp/adapters/network.py:349`), Messenger
  (`messenger/adapters/network.py:485`), Instagram
  (`instagram/adapters/network.py:295`).
- The dispatcher runs the adapter inside `callguard.during(permit, ...)`; a
  late `still_allowed()` recheck is made before the write, an unknown write
  outcome locks the guard against further writes, and a reported DONE without
  an observed write is only a warning, never trusted as "nothing was sent"
  (`flows/services/dispatch.py:74-94`; `kernel/callguard.py:1-30`).
- The journal insert is `ON CONFLICT (tenant_id, idempotency_key) DO NOTHING
  RETURNING *`; only the call that inserts runs the action, and an existing
  pending/running row is returned as UNKNOWN rather than re-run
  (`effects/adapters/journal_sql.py:86-104`; `service.py:103-111,189-199`).
- Channel/chat sends and bot changes also go through the journal and stop
  switch (`channels/services/service.py:124-139,187-234`).

### 5. Tenant isolation at the data layer

- Every normal transaction sets the tenant GUC with
  `set_config('kazsocial.tenant_id', $1, true)` **inside the transaction**,
  after the isolation statement and before caller SQL
  (`storage/adapters/postgres.py:732-746`; SQL constant
  `storage/ports.py:70`). The `true` makes it transaction-local.
- Nested transactions in the same task reuse the savepoint and **refuse a
  different tenant, isolation or mode** (`postgres.py:754-767`). A child task
  does not inherit the parent's connection: the held record stores the owning
  task and the check requires `held.task is current_task()`
  (`postgres.py:710-715`), so a spawned task acquires its own pooled
  connection and binds its own tenant.
- Connections are reset before hand-out and before return: rollback if not
  idle, `DISCARD ALL`, then an explicit check that
  `current_setting('kazsocial.tenant_id', true)` is empty; a connection that
  fails reset or had an error/cancellation is closed, never reused
  (`postgres.py:506-553`, `_RESET_SQL` at `:79`).
- The tenant-less `dispatcher_transaction` binds no GUC
  (`postgres.py:807-820`); it is used only by the identity/route SECURITY
  DEFINER functions and `tenant_ids()`. Direct tenant-table SQL there would
  hit policies of the form
  `tenant_id = current_setting('kazsocial.tenant_id')::uuid`, which is not
  true for NULL — i.e. fail closed (no cross-tenant read; a missing GUC raises
  rather than matching).
- RLS is enabled **and forced** with a tenant policy on tenant tables
  (representative: `effects/migrations/0001_effects.sql:38-40,64-66`; the
  pattern repeats across modules, and the gate checks the shape at
  `options/gates.py:2634-2646`). Forced RLS binds the table owner too;
  migrations temporarily lift forcing only inside the owner-only migration
  transaction and re-force before commit
  (`postgres.py:957-988,1097-1121`).
- The runtime pool uses the least-privilege `kazsocial_app` DSN
  (`composition/commands.py:173-187,242`); only CLI migration/role commands use
  the owner DSN (`commands.py:677,700,775,901`).
- All 44 `SECURITY DEFINER` function headers in module migrations pin
  `search_path = public, pg_temp` (verified by scanning every migration).
- Identity SECURITY DEFINER functions are narrow: token redemption is a single
  `DELETE ... WHERE ... RETURNING user_id` (atomic one-time spend,
  `identity/migrations/0002_sign_in.sql:181-188`); code attempts are counted
  before compare (`:191-198`); session resolution re-checks active membership
  and tenant activity (`:356-377`); tenant switching re-checks membership
  (`:381-405`); session creation enforces active user + membership and the
  session cap (`:325-353`).

### 6. Authentication, sessions and API authorization

- Passwords: PBKDF2-HMAC-SHA256, 600,000 iterations, 16-byte per-password
  salt, constant-time comparison, and a fixed dummy hash for unknown users so
  the unknown-address path performs the same work
  (`identity/adapters/password_pbkdf2.py:24,34-49,81-94`). Password length is
  capped before hashing to prevent CPU abuse (`:72-73,83-84`).
- Sign-in applies per-IP and per-account rate rules before the lookup and
  returns the same FAILED/LOCKED outcome for unknown address, wrong password
  and disabled account (`sign_in.py:145-161`); persistent lockout is described
  in SEC-04.
- Session tokens are `secrets.token_urlsafe(32)` and stored only as SHA-256
  (`sessions_postgres.py:36-37,90,104-106`). The cookie is
  `__Host-kazsocial_session; Secure; HttpOnly; SameSite=Lax; Path=/`
  (`api/http.py:41,241-246`).
- Cookie-authenticated state changes require the `Origin` header to be present
  and equal to the configured origin — checked once before body handling and
  again in the cookie auth path (`api/http.py:429-436,521-522`). Bearer
  requests are not subject to ambient-cookie CSRF and correctly skip the
  cookie-only check.
- Every MEMBER route goes through `_permitted` → `deps.may`
  (`api/http.py:543,573-578`; composition implementation
  `composition/lending.py:61-70`). A `NULL` permission cannot act as a
  wildcard: the SQL predicate `p.permission = p_permission` is false for NULL
  (`tenancy/migrations/0006_suspended_members.sql:25`).
- API keys: the presented key is `{tenant_id_hex}.{secret}`; the lookup is
  tenant+hash scoped, checks expiry/revocation/tenant-active/member-active,
  personal keys are intersected with the owner's current permissions in SQL,
  and the returned hash is compared with `compare_digest`
  (`identity/adapters/machine_postgres.py:189-217`). The API layer additionally
  requires the route permission to be covered by the key's scopes
  (`api/http.py:551-571`; `api/contract.py:171-176`).
- The tenant on every request comes from the resolved session/key, never from
  a body field; the only cross-tenant `Context` constructions derive the
  tenant from server-side state (OAuth one-time state compared to the session
  tenant, `api/handlers.py:644-664`; the member's own organisation list,
  `api/watch.py:127-141`).
- Request bodies are counted against limits as they arrive with a slow-body
  timeout (`api/http.py:357-377`), the query string is capped (`:411-412`),
  security headers are applied to every API response (`:54-61,319-325`), and
  the catch-all logs only the exception type, never its message
  (`:313-315`).
- X-Forwarded-For is honoured only from explicitly named trusted proxies;
  otherwise the socket peer is used and a warning is emitted
  (`api/http.py:379-395`; default `trusted_proxies` is empty,
  `api/handlers.py:138`, `composition/commands.py:506`).
- Declared-but-unimplemented sensitive routes fail closed with 501:
  `auth/emergency-access`, `auth/impersonate(/end)`, `oauth/token`,
  `oauth/authorize`, `hooks/approvals/{bridge}`, `hooks/plugins/{plugin_key}`,
  `hooks/notifications/{medium}` have route rows but no `@route` handler in
  `api/` or any module (handlers register only through
  `api/handlers.py:155-162`). There is therefore no live unauthenticated
  break-glass or approval-bridge endpoint in this tree.

### 7. Webhook verification-before-processing

- **Chat apps:** the URL key is a 256-bit random value stored only as its
  SHA-256 digest (`channels/adapters/store_postgres.py:134-135,148-171,398-399`).
  Routing resolves the digest to tenant+connection and refuses disabled
  connections/modules (`store_postgres.py:388-426`). The service verifies the
  signature **before** the challenge handshake and before `receive`
  (`channels/services/service.py:344-369`), and the desk verifies again before
  parsing/acting (`channels/services/desk.py:442-461`). A failed read raises
  (so the platform retries) rather than being treated as "no secret"
  (`desk.py:594-605`).
- **Network webhooks:** the address key is hashed and routed first
  (`runtime/services/webhooks.py:159-185`); deliveries verify the body against
  **each account's own secret** and only signed account ids receive items
  (`webhooks.py:318-341,457-464`; `runtime/services/host.py:355-401`).
  Unsigned deliveries are `401`; an unreadable secret yields 503 "try again",
  never acceptance (`webhooks.py:459-462`, `host.py:397-400`). Body
  challenges are verified by signature or per-account challenge token before
  the challenge is echoed (`webhooks.py:249-281`); GET challenges iterate the
  account's signing/challenge secrets inside context-scoped values and the
  adapter only echoes when its own check passes (`webhooks.py:284-306`;
  `conversations/ports.py:1717-1764`).
- **X:** the CRC challenge validates the token shape and verifies the signed
  `crc_token&nonce` string before looking up or decrypting anything, and a
  missing app/secret refuses (`networks/x/adapters/webhooks.py:288-319`).
  Deliveries verify the raw body before JSON parsing
  (`webhooks.py:322-368`); rotation accepts current+previous secrets
  (`:347-353`).
- **Meta (WhatsApp/Messenger/Instagram):** `X-Hub-Signature-256` is
  HMAC-SHA256 over the raw body with constant-time comparison and exactly one
  header (`whatsapp/adapters/network.py:105-113,160-167`;
  `messenger/adapters/network.py:200-208`); the GET hub challenge compares
  `hub.verify_token` with the account challenge secret using
  `hmac.compare_digest` and only then echoes `hub.challenge`
  (`whatsapp/adapters/network.py:169-180`;
  `messenger/adapters/network.py:210-220`).
- **Signature core:** repeated signature/timestamp headers are rejected
  (`security/ports.py:619-630`); timestamp tolerance is enforced for schemes
  that carry a timestamp (`ports.py:820-833`); candidate count and key-set size
  are bounded (`signing.py:72-79,256,272`); JWT verification pins the
  algorithm to the scheme, rejects `crit`, validates `exp/nbf/iat/iss/aud` and
  the body claim with constant-time comparison (`signing.py:225-283`).
- **One-time link codes:** codes are `secrets.token_hex(4)` (32 bits), stored
  as SHA-256, and redemption is a single conditional
  `UPDATE ... WHERE verified_at IS NULL ... AND code_expires_at > now()
  AND verification_code_hash = %s RETURNING *` — concurrent attempts cannot
  both win (`channels/adapters/store_postgres.py:585-648`, spend at
  `:624-632`). Online guessing is throttled per chat sender before redemption
  (`desk.py:1064-1076`; 5 attempts / 15 min,
  `store_postgres.py:493-500,650-666`), and codes expire via the configured
  TTL. The 32-bit code space is the one place where entropy is deliberately
  human-scale; the sender-keyed attempt limit is the compensating control. An
  attacker able to rotate many chat accounts gets more guesses, but the code
  space and TTL make this impractical; a per-code attempt counter would be a
  useful extra layer.

---

## Explicitly NOT covered by this pass

To keep the pass bounded and honest, the following were not audited and
should be covered by later passes:

1. **The other ~34 modules' business logic** — flows/agent loop correctness
   (the prior December reviews already cover much of this), knowledge
   ingestion and document parsing, model providers/prompt handling,
   metering/billing, audit-log content, jobs/leases, backups, and the
   moderation pipeline. Only the send/dispatch path and its permit boundary
   were traced here.
2. **Deployment and infrastructure hardening** — Docker/Compose/Helm charts,
   reverse-proxy/TLS termination, Postgres `pg_hba.conf`/TLS/logging/role
   provisioning in production, secret-file distribution and rotation,
   backups and disk encryption, OS/container isolation, and the actual
   `web.trusted_proxies`/`public_origin` settings used in deployment.
3. **Dependency risk** — known CVEs and supply-chain review for `xdk`,
   `httpx`/`httpcore`, `psycopg`, `cryptography`, `requests`, etc.; no
   `pip-audit`/SBOM work was done (network/commands prohibited).
4. **Live platform behaviour and terms** — X/Meta/chat-platform signature
   schemes were checked against the code and the comments citing docs.x.com
   (25 Dec 2026), but no live endpoints, tokens or real payloads were used,
   and platform terms/floors were not re-read.
5. **OAuth/OIDC/SAML/SCIM** — the route rows and some service/adapter code
   exist, but the HTTP token/authorize handlers are not wired in this tree
   (501), and the SSO service methods are largely `NotWired`; the OAuth
   state/PKCE implementation was not deeply reviewed.
6. **The web UI** — `kazsocial/ui` pages, their rendering/escaping and the
   UI's own CSP (the API's strict `default-src 'none'` headers apply to API
   responses; static UI is served by `api/web.py` and was not reviewed).
7. **The SQLite development adapter** (`storage/adapters/sqlite_dev.py`) and
   any dev-only composition; it is explicitly not the production store.
8. **Migration SQL beyond the identity, effects, RLS/role spot checks** —
   the full migration history and the Postgres schema test
   (`tests/test_schema_postgres.py`) were not executed, per the read-only
   mandate; the "RLS enabled+forced on every tenant table" property is
   supported by the gate code and representative migrations but was not
   independently verified against a live database.
9. **Performance/flood behaviour** — connection-pool exhaustion, queue
   growth and memory under sustained webhook/API floods were assessed by code
   reading only, not load-tested.
10. **The remaining channel adapters** (Telegram, Slack, Discord, LINE, etc.)
    — the shared verification/dispatch core and the Meta/X adapters were
    reviewed; each individual chat adapter's signature and parsing code was
    not.

## Notes for the next auditor

- The codebase has strong gate tests (`tests/test_gates.py`,
  `tests/test_kernel_gates.py`, `tests/test_platform_adapters.py`,
  `tests/test_platform_schema.py`) that enforce many of the properties traced
  here; prefer running them in the permitted environment before re-deriving
  findings.
- The December 2026 reviews in `docs/reviews/` are largely runtime-logic
  findings; several High items (permit enforcement, webhook-before-verify,
  mutable desk connection) appear fixed in this tree. Verify against current
  code before re-reporting.
- The natural next security pass after this one is (a) the per-channel
  adapter signature/parsing code, (b) the knowledge/model outbound path (which
  also uses the pinned client and handles untrusted fetched text), and (c) the
  deployment charts and Postgres role/TLS configuration.
