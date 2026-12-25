# later-1

The open lines of parts 1 and 6 in `docs/first-run-open.md` are settled.
The record of each line is under "Settled by later-1" there.

## What was wrong in the code

- High. A withdrawal heard after a write was only noted. The account was
  closed after the journal finished, so a worker that died there left the
  account connected. It could still be polled and asked through `require_open`.
  The close now happens before the journal is finished. A note that is not yet
  applied is treated as closed: nothing is asked, polled or sent, and a renewal
  of that row is refused. The closing commits before the refusal, so the
  refusal does not undo it.
- Medium. Saving a flow that names a missing policy, person, circuit, workspace
  or member returned the database's own error. The words were named in the
  code and never defined. They are sentences in both languages.
- Medium. The setup page failed entirely when one step could not be answered.
  That step is unknown, and the rest of the page is still returned.
- Low. An edited draft replaced the staff card twice: once because the request
  closed, and once because the clean-up ran. A card that has a clean-up is
  replaced once. One card is sent and recorded once.
- Low. The X account service imported a helper from the webhook adapter. The
  helper lives in the X ports.
- Low. Both guides omitted `ProposedAction.subject_id`. They name it now.

## What was out of date in the tests

Staff are told which floor refused, by its title and its id, in both languages.
Arabic-Indic digits fold to western digits, the same way a stop word, a search
and a stored name fold, so those three do not differ. The poll stand-ins now
carry `trace_id` and `workspace_id`. The runtime stand-ins carry
`streaming_channels`. The housekeeping order is content limits, then erasing.
Callable stubs that remain are 131, and each is still called. Built methods
that the stub scan still called are declared wired. A sync helper with no
context is not a stub, and an async generator counts as async.

## What holds

The tests named in "Settled by later-1" passed on this copy, each file at most
one run at a time, against a disposable database where the test needs one.
No call left the machine. The structure rules reported nothing.

## Still open

The Helm chart lines in `docs/first-run-open.md` stay as they are: helm is not
on this machine, so the chart was not rendered. The other sections of that
file were not this task.
