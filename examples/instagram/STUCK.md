# Where the guide failed (kept while working)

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
