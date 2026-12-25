# Escalation

25 Dec 2026. Branch `escalation`. No push.

## What was built

When an approval is not decided in the time its policy gives, the next person
or group in the chain is asked, once. The chat card goes through the desk and
the effect journal. The bell uses the notifications that already exist. The
web queue shows the request only to whoever may decide it now, and the earlier
card says it was passed on.

The first valid decision counts, once. A later decision by the earlier person
is refused. When the chain ends, the request expires, is rejected, or keeps
waiting, as the policy says. Time never approves it. Quiet hours and a
suspended organisation leave it where it is.

A rejected or expired request, including one to delete a post, tells the
person who made it, once, with the reason, in their language.

Saving or switching off an approval policy writes who changed it and what the
rule became. People who may see policies read that on the web. The record has
no message and no secret.

## What holds

A chain is ordered steps. Each step is one role or one member, and the minutes
before the next. `on_expiry` of `escalate` means the request keeps waiting
after the last step. The moderation escalation rules in
`docs/progress-x-signin.md` are a different record and were not built here.

## What is still open

The staff form does not edit a chain. Changing one there keeps the steps it
already has. A chain is saved through the approval-policy service. The
moderation path (`save_escalation_rule`, `evaluate`, the flow holding a reply)
is still unwired.

## Checks

`tests/test_approval_chain.py`: 8 passed, on the disposable database.
`rules.py`: no line. The read table in `tests/test_could_not_tell.py` names
the chain's reads beside the expiry it already named.

## Changed when it was read (25 December)

- The notice to the asker no longer carries the reviewer's comment: a comment may quote
  a person, and the copy would have outlived an erasure. It points to the request's page.
- A notice that cannot be stored is logged and tried again. It holds up no other approval.
- Low, open: each pass looks at every closed request of the organisation for untold ones.
  Repair: an index or a mark, once there are many.
