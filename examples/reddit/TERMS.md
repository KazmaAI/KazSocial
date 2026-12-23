# Reddit: the terms, and what this module does about them

**None of Reddit's pages could be read on 23 December 2026.** `redditinc.com` and
`www.reddit.com` were refused by the fetch tool; `support.reddithelp.com`
answered 403 (Data API Wiki and Responsible Builder Policy). No other route was
tried. Every line below is recalled from memory and is UNPROVED. A person must
read the pages before a real account is connected.

| Recalled rule | Where it would be stated | What the module does |
|---|---|---|
| Deleted content and deleted accounts' data must be removed (48 hours is recommended) | Data API Terms, Data API Wiki | Every poll asks again about 100 stored comments, oldest check first, and reports deleted or removed ones |
| API access needs Reddit's approval; commercial use needs an agreement | Responsible Builder Policy, Developer Terms | Not enforced. The organisation must obtain it |
| Automated accounts must say they are automated | Responsible Builder Policy | Every reply ends with a fixed line in English or Arabic |
| No unsolicited private messages or replies | Responsible Builder Policy, User Agreement | Replies only to a stored mention or answer; private messages and new posts are held |
| About 100 requests a minute for each OAuth client; `X-Ratelimit-*` headers | Data API Wiki | Stops until the reset |
| A unique User-Agent | Data API Wiki | Refuses to call without one |
| No training on Reddit content, no inference of sensitive traits | Data API Terms | The module does neither |
| A comment holds at most 10000 characters | API documentation | Setting `reddit.reply.max_chars` |

## Known limits

- Only as many comments are rechecked as the poll rate allows: 100 each poll. With
  N stored comments, a deletion is noticed within N/100 polls.
- The reviewer approves the text without the disclosure line the module adds.
- An organisation's own opt-out words are not read; the built-in ones are.
- A removed comment that a moderator later restores stays erased.
- More than 1000 inbox items between two polls would be lost.
- Connect is not wired: save the account and call `save_credentials`.
- Nothing in KazmaX calls `poll` on a timer: the installation must.
