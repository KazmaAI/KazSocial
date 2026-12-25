# later-2

Repairs from `docs/first-run-open.md`, sections fix-rest7 and fix-sweep. Nothing new was built.

## What was repaired

- Instagram image, carousel, story and mention reply are stubs. No flow writes the extra they need. `publish` and `reply` still run when called. A private reply binds `reply_privately` with role `in_reply_to`, so the comment id is what is sent.
- An MCP tool is allowed by `tool.mcp.<name>` and denied when no policy names that tool.
- The web reaches a network's own account service by the id that network declares. `t.co` and `x.co` are declared by networks.x. The addresses answer as before.
- `EVENT_EFFECTS` for a deleted post lives in the X ports.
- Out-of-date tests were brought up to date and kept strict. See `docs/first-run-open.md`.

## What holds

- A direct image, carousel, story or mention call still does what it did.
- A private reply still names the comment.
- Seal on the audit log still raises NotWired. The other audit methods run, and the option stays a stub.

## Still open

- `test_every_network_module_matches_the_contract` still fails on WhatsApp: `send_private` refuses with no recipient, and an approved template is not sent. That was already there. Instagram, Messenger and X are clear.
- The sweep's `get_account` reads are named `kazsocial_platform_noted`, which is the function that statement calls. Part 1 of each of the three phases passed after that rename, faults included. The other seven parts were not run again.
- The unread note that a failed `embed` is swallowed was not the failure, and it was left.
