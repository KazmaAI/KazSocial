# Staff accounts (branch staff-accounts)

Not run: tests are forbidden on this PC. The code and the SQL were checked by
reading. `tests/test_staff_accounts.py` (7) and `tests/test_staff_sign_in.py`
(8) collect and have never run.

## Built

- Tenancy `0013_staff_accounts.sql`: custom roles changed and deleted, members
  changed, invitations.
- Identity `0002_sign_in.sql`: the functions through which the runtime reaches
  credentials and sessions, the lock of an account, session-ending triggers,
  API keys and service accounts, the platform organisation (for TOTP seeds).
- Stores: users, PBKDF2 passwords, one-time tokens, recovery codes, TOTP,
  sessions, the session policy, API keys and service accounts, and the
  in-process rate limiter.
- Services: provision; invite, revoke, accept, suspend, reactivate, offboard;
  password sign-in, second factor, sign-out, forgot and reset password, switch
  organisation; change password, enrol and confirm TOTP, recovery codes.
- New options `identity.account.totp.confirm` and
  `identity.password_reset.complete`: the gate allows one wired method per
  option.

## The path of a new person

1. The operator calls `TenantService.provision` over the owner's connection.
2. The owner (or an invited person) asks `forgot_password`, sets a password
   with `reset_password`, which proves the address, and signs in.
3. An owner invites with `invite_by_email`; the person, signed in, accepts with
   `accept_invitation` and moves there with `switch_organisation`.
4. The person adds an authenticator app and recovery codes.

## What holds

- Secrets are stored as hashes (TOTP seeds sealed by the vault). PBKDF2 is
  HMAC-SHA256 with 600,000 iterations:
  <https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html>,
  read 2026-12-25. A weaker hash is renewed at sign-in.
- Suspension, removal, a new grant or a changed role end the sessions in the
  same transaction, so the next session has a new secret. Removal also revokes
  the member's keys. A password change ends every session.
- 10 attempts per account and 50 per address in 15 minutes, counted whether or
  not the account exists; 10 failures also lock a known account in the database.

## Open

- Nothing sends mail. `InvitationMail` and `AccountMail` are protocols the
  installation must supply; without one, invite and forgot raise `ConfigError`.
- Nothing composes these services or serves them over HTTP. The vault must be
  given to `BuiltinTotp` as `config["secrets"]`, and `TenantService` needs a
  tenant store over the owner's connection.
- The rate limiter counts in one process.
- `forgot_password` takes longer for an address that exists (it sends mail).
- `redeem_invitation` takes no token; only `accept_invitation` should call it.
- Organisations cannot require two-step sign-in yet: that setter is not wired.
- Removing an authenticator app is not wired, and enrolling while one is in use
  is refused. A person who loses it signs in with a recovery code.
- Attempts and sign-ins are not kept as events; `sign_in_events` and devices
  are `NotWired`.
- `tenants_of` asks each organisation in turn; it is slow with very many.
- Still `NotWired`: IP allowlists, SSO connections, workload identity, access
  governance, the machine services, the rest of the organisation and workspace
  stores, and handing over a removed member's work.
