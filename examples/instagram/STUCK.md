# Where the guide failed (kept while working)

1. [medium] The obvious name is taken. Guide section 3 says "choose another name or `--prefix`, or use that
   module". `scripts/new_module.py network instagram` answered "prefix instagram. ... already owned by
   networks.instagram (shipped)". Every option of that shipped module is a stub (listed from the installed
   registry), so "use that module" leads nowhere and an outside Instagram module cannot use the `instagram.`
   ids. I used `--prefix igdm.`. Would have helped: "A shipped module whose options are all stubs cannot be
   used or extended; choose another prefix."
