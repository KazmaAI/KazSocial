# Where the guide failed while building a Telegram network module

Honesty first: this list was written at the end from the session's record, not
item by item as each happened.

## Blockers

1. **[blocker] A webhook body that does not name the account.**
   Wanted: several bots of one organisation. Guide (section 3, "What it answers"):
   "Each item goes to the account its `external_account_id` names". A Telegram
   update carries nothing that names the bot, and `receive(headers, body)` gets
   no account. Did: made each secret token `<bot id>_<random>` and read the id
   from the header, after `verify_webhook` compared the whole header. It relies
   on the guide's sentence that an item is kept only when that account's secret
   verified the delivery. Sentence that would help: "When the body does not name
   the account, do X", with a supported way to learn which account's secret
   matched.
2. **[blocker] The guide's flow example does not run.** Section 3, "The flow
   that answers a private message": `status=ACTIVE, approval=FlowApproval.POLICY`.
   Result: `psycopg.errors.CheckViolation: new row for relation "flows" violates
   check constraint "flows_check"`. An active POLICY flow needs an
   `approval_policy_id`, which the example and the guide never mention. Found by
   reading the table's constraints in my own database. Did: used `AUTOMATIC`
   (approval still comes from `governor.private_approval`). Sentence: "An active
   flow with POLICY needs approval_policy_id; otherwise use AUTOMATIC, and the
   governor's approval setting still applies."

## Wrong

3. **[wrong] "Send the string only in the header"** (section 3, "The access
   token's reference"). The Bot API puts the token in the URL path. Did: put it
   in the path. Sentence: "Where a platform requires the token in the URL, the
   pinned client masks these shapes: ...".

## Missing

4. **[missing] No end-to-end example for a webhook network.** The composition
   script polls the X simulator; its last paragraph says "receive through
   `runtime.host.webhook`". Had to assemble: `save_account` with
   `webhook_secret_ref` (which is `SecretRef.id`), `reply_window=NONE`,
   `open_webhook`, `join_webhook`, the header, an `http` simulator given through
   `module_config`. `host.webhook` and `host.receive_webhook` are both named.
5. **[missing] A token from the console** points at `examples/line` and its
   adapter for `save_token_ref`. Not opened. SQL from an adapter is not shown:
   the session's methods, the placeholder style (`%s`), the row type. Read
   `storage/ports.py`, and then `_adapt` in `storage/adapters/postgres.py`
   (another module's internals).
6. **[missing] Registering the webhook** (Telegram's setWebhook, with the secret
   and `allowed_updates`) has no port method, permit or example. Left to the
   operator (TERMS.md).
7. **[missing] A platform's own opt-out command.** Telegram users send `/stop`.
   It is not a built-in word, and the guide says the adapter does nothing. The
   end-to-end run shows `/stop` raising a card until the organisation adds it.
   Sentence: "A module declares its platform's opt-out words in ...", or a
   leading `/` should be ignored.
8. **[missing] Which database the runtime example should use.** The guide says
   what the owner needs, not how to get a disposable Postgres with a published
   port. `KAZMAX_TEST_PG_CONTAINER` is not in the guide; the named container
   publishes no port, so I started my own.
9. **[missing] The README does not link the developer guide.** Its document
   table stops at 08.
10. **[missing] A platform with no lookup for `reconcile`.** Telegram has no way
    to ask whether a message was sent. Returning `unknown` works; the guide does
    not say that a wired `reconcile` may always answer it.

## Unclear

11. **[unclear] Opt-out by first word.** "or starts with one" is documented, but
    the effect is severe: my test edit "Cancel nothing, where is my parcel?"
    opted the person out. Nothing was printed; the only sign was that no card
    came. "Cancel my order, please" would do the same to a customer.
12. **[unclear] Errors that do not help, during runs that passed.**
    `An execution was not recorded: RaiseException` (printed during the step
    that presses a superseded card) and
    `An approval completion could not be read: NotYet` (during the rate-limit
    step). Neither says whether anything is wrong. Cause not investigated.
13. **[unclear] The check is silent for minutes.** It took about 4 to 5 minutes
    on a loaded machine; after two lines nothing appears until migrations end.
    My first run was killed by a 2-minute limit. Sentence: "Allow several
    minutes."
14. **[unclear] `ConfigError` for a timeout** (section 3). The guide does not say
    whether it also covers refusals before anything left. Treated all as
    `UNKNOWN`, which can leave an unsent reply unsent.
15. **[unclear] How to mark an option wired.** The guide says `Status.WIRED` but
    not the import or the `status=` argument. Read `kernel/options.py`. Also
    read `kernel/errors.py` and `kernel/base.py` for `RefusedBeforeEffect` and
    `_not_wired`.
16. **[unclear] The copied starter carries much that is not yours:** `checks.py`
    (the guide's quoted blocks), `http_call.py`, a notes table, and profile
    notices that say the terms were "Read on 17 December 2026" at example.com.
    The guide does not say what to delete. I removed or rewrote it all.
17. **[unclear] An edit that changes no word** still replaces the waiting card
    (seen in step 8). Telegram says `edited_message` may fire for changes a bot
    does not use, so staff may see a second card for the same words.

## What worked at the first try

Copying the starter with `new_module.py`; installing it; the module check
reported no problems on its first complete run; the webhook entry, secret
refusal, one reply after approval, a repeated update, two bots on one address,
the edit superseding the old card (once my test text stopped being an opt-out
word), block and unblock, the rate-limit wait and retry, and the unanswered send
not being repeated; `add_module` onto a Company profile.
