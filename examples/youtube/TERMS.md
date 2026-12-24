# YouTube API terms, as read on 24 December 2026

Sources: developers.google.com/youtube/terms/developer-policies (the page shows no "last updated" date),
developers.google.com/youtube/terms/api-services-terms-of-service (no effective date in the text),
and the v3 reference and guides. Read through an automated fetch that paraphrases: confirm each rule on the
page before relying on it.

| Rule | Page section | What it means for this module |
|---|---|---|
| No automated comments without the user's prior specific and express consent | III.I.2 | Floor `youtube.floor.consent` (tenant setting). |
| Each write is clearly identified and expressly consented to before it runs; users keep final control | III.E.3.4, III.C.3 | Profile requires approval. A floor cannot require it (STUCK 1). |
| Authorized data other than tokens and statistics: at most 30 days, then delete or refresh | III.E.4.b-d | Tracked comments are re-read daily; unverifiable ones are removed after 29 days. Names are not refreshed (STUCK). |
| Keep stored data consistent with YouTube | III.E.4.e | The recheck reports edits and deletions. |
| Delete on a user's request within 7 days | III.E.4.g | Operator duty: `runtime.host.erase_person`. Not automated. |
| Revoked in the client: revoke the token at once, delete within 7 days | III.D.2.3 | `disconnect` revokes; the next poll reports every tracked comment deleted. |
| Revoked at Google: delete within 30 days; check periodically that tokens still work | III.D.2.3 | `invalid_grant` at a poll does the same. A send that meets it first does not (STUCK). |
| One API project per API client; do not circumvent quota | III.D.1.3, ToS 15 | One shared daily quota for every organisation. |
| Do not aggregate data across content owners | III.E.2 | Rows are per organisation. |
| No write actions for child-directed clients | ToS 9.1(iii) | Operator duty, not enforced. |

Platform facts: 10,000 units a day, reset at midnight Pacific; list calls 1 unit, `comments.insert` 50.
No page read states a comment length limit, a reply window, or a webhook for comments.
A thread carries at most five replies inline; `comments.list` gives the rest.
No private messages.

Not proved by any page read: the order of `comments.list`; whether `order=time` moves a thread up on a new
reply; what `comments.list?id=` returns for a held or rejected comment, or when one of several ids is gone
(the simulator assumes 404 `commentNotFound`); how long a page token lasts.
