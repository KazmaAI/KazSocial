# Where the guide failed (kept while working)

No critical item: nothing sent twice, nothing sent without approval, nothing reached another organisation and
no secret was shown in any run. High: 3, 4, 5, 6, 13. Medium: 1, 2, 7, 8, 9. Low: 10, 11, 12.

1. [medium] The obvious name is taken. Guide section 3 says "choose another name or `--prefix`, or use that
   module". `scripts/new_module.py network instagram` answered "prefix instagram. ... already owned by
   networks.instagram (shipped)". Every option of that shipped module is a stub (listed from the installed
   registry), so "use that module" leads nowhere and an outside Instagram module cannot use the `instagram.`
   ids. I used `--prefix igdm.`. Would have helped: "A shipped module whose options are all stubs cannot be
   used or extended; choose another prefix."
2. [medium] `does_not_match_role`: "igdm.network: send_private does not match role in_reply_to" (run
   51648455667). Meta's private reply answers a comment, so I bound a private action to `send_private` with role
   `in_reply_to`. Guide section 3 ("From the starter to a working path") lists the roles but not that each role
   needs a method with a given parameter name, and "what to do" in the error does not say which methods a role
   takes. Way round: bound `("igdm.private_reply", "reply", "in_reply_to")` and branched on `permit.action`.
   Would have helped: a table "role -> port methods it may be bound to".
3. [high] One Meta app has one callback URL, and one delivery carries entries of many accounts, so of many
   organisations. A KazSocial webhook address belongs to one organisation. Guide, "A network's webhook
   address": "An item naming any other account ... is dropped and counted"; it says nothing of one URL for many
   organisations. Run 51648759566: the delivery handed to organisation A's key stored A's two entries, DROPPED
   B's entry and answered 200, so Meta never sends it again. Way round, tested in the same run: the operator's
   own HTTP route hands the same body and headers to every organisation's key (each organisation keeps the app
   secret in its own vault). The guide does not say this is allowed, how the route learns the keys (each is
   returned once), or what to answer when one of the calls says 503. Would have helped: a supported
   "one address, many organisations" route, or a paragraph on the fan-out. (The other way, one Meta app for
   each organisation, needs App Review for each.)
4. [high] Every account of one app is signed with the same app secret. Guide: "Give each account its own
   secret" - Meta does not allow that. It matters for a body that names no account, such as the data deletion
   callback: with two accounts of one organisation on the address the request is dropped ("dropped 1"), the
   person's words and handle stay, and the answer is 200. With one account it erased them (same run). Would
   have helped: "an item with no account id goes to every account of the address whose secret verified, for
   DELETES_PERSON".
5. [high] Meta's data deletion callback cannot be answered. Guide section 2, "How the platform proves a
   webhook", lists what cannot be verified but not a signature inside a form field. (It can in fact be checked:
   my `verify_webhook` hands the `signed_request` parts to `verify_signed_request` as a header and a body, and
   that worked.) The answer must be JSON `{url, confirmation_code}` for this request; `DeliveryAnswer` is fixed
   words only, so the reply body was empty. Also `user_id` there is an app-scoped id and may not be the id
   messages carry (not verified). Way round: Meta accepts a data deletion instructions URL instead; then a
   person erases by hand, and I found no guide call for "erase this platform user id".
6. [high] A deleted comment keeps its words. Meta documents no webhook for a deleted comment. Guide ("When the
   platform refuses the credentials") says the core never calls `deletions`, and nothing says who else would
   for a webhook network: there is no poll beside a webhook. In run 51648759566 the platform refused the reply
   and the comment's text stayed stored. Would have helped: a scheduled `deletions` call, or a documented way
   for a refused send to report "this content is gone".
7. [medium] A person who blocks the account is not reported by any Instagram webhook I found. A send can only
   answer REFUSED or UNKNOWN; it cannot say "this person cannot be written to", so their other waiting replies
   stay waiting. Guide "Someone who is gone" covers only platforms that report it. Would have helped: an
   outcome or an exception from a send that records the block.
8. [medium] "Say it is automated" cannot be done properly by a module. Meta asks for it at the start of a
   thread, after a long gap and on a hand-over from a person, where law requires it. The guide says the text
   belongs in the draft, but a module has no hook to tell the drafting model, `ProposedAction` does not say
   whether this is the first reply of a thread, and a floor can only refuse. My floor refuses every private
   draft without "automated"/"آلي": a model that does not say it gets no card. Would have helped: a
   per-network drafting instruction, or a "disclosure due" fact for floors.
9. [medium] One comment gets one flow. Meta allows both a public reply and one private reply to a comment; the
   guide says "the first flow that matches is the one that runs". I did not find how to offer both (not
   tested).
10. [low] The guide sends a developer into `examples/line` and `examples/mastodon` for the token table and
   others. I was not allowed to open them; the guide's text ("SQL from your adapter") was enough.
11. [low] No documented way to unit test a wired send: it needs a `Permit`, the module may not build one, and
   the guide names no test helper. My own tests cover only "no permit sends nothing"; the real sends are tested
   through the whole runtime.
12. [low] Section 5's example end to end is written for a polled X network. For a webhook network I had to
   combine it with `add_module`, `open_webhook`, `join_webhook` and `save_account` from four places.
   A webhook version of `first_reply.py` would have helped.
13. [high] A message a floor refuses before approval disappears quietly. Run 51649462139: a private draft my
    disclosure floor refused gave no card, the count of `flows.run_refused` events did not move, and the
    message's text was already emptied, so staff are shown nothing and nobody is answered. The same held for a
    message older than 24 hours (no card; the events listed were for the edit and the unsent message). The
    guide promises that event only for "a refusal after the approval". I did not look at the flow run or inbox
    tables. Would have helped: an event for a refusal at decide time, or a sentence saying where to see it.

Not the guide: Meta's pages show Instagram Login comments as `entry[].field/value` and Facebook Login ones as
`entry[].changes[]`; I read both. Rate limit codes 32 and 613 were on no page I could read, so only 4, 17 and
HTTP 429 are treated as "slow down".

Only because nothing may run on this PC: item 2 and the runtime behaviour in 3, 4, 5, 6 and 13 could only be
learned from paid GitHub runs (three were used).

## What worked at the first try

The copy command and its refusals; the manifest, kinds, options, profile and migration from the starter; the
signature as `SignatureScheme` data; the challenge with `challenge_secret`; the module check's database half
(one finding in all, item 2); edits, deletions, unreadable messages, opt-out words in both languages, repeated
deliveries, `CredentialsRefused`, an unanswered send, and the approval path, all as the guide describes them.
