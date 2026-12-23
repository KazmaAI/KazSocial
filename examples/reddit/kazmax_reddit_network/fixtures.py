"""Values the module check uses: the token row it finds, and Reddit's answer.

The check answers every request with one body, so this one satisfies the token
call, the inbox, the info lookup and the comment call at once.
"""

from __future__ import annotations

ROWS = {
    "reddit_tokens": {
        "client_secret_ref": "00000000-0000-7000-8000-0000000000aa",
        "refresh_token_ref": "00000000-0000-7000-8000-0000000000ab",
        "access_token_ref": "00000000-0000-7000-8000-0000000000ac",
        "expires_at": 0,
    },
    # The kind is a CHECK of literals, so the check needs one of them.
    "reddit_watched": {
        "external_id": "t1_madeup", "kind": "reddit.mention", "edited_at": 0,
        "next_seq": 0, "gone": False,
    },
}

#: The comment ids the check replies to. It refuses a reply that does not
#: complete, and this adapter only answers a comment Reddit still shows. The
#: guide does not name these ids; they were read off the check's calls.
_ASKED = ("in_reply_to_external_id-harbour", "post-0", "post-1")

HTTP_ANSWER = {
    "status": 200,
    "headers": {"x-ratelimit-remaining": "99", "x-ratelimit-reset": "600"},
    "body": {
        "access_token": "made-up-access-token",
        "expires_in": 3600,
        "data": {"children": [
            {"kind": "t1", "data": {"name": name, "body": "Made up.", "author": "made_up",
                                    "author_fullname": "t2_made_up"}}
            for name in _ASKED
        ]},
        "json": {"errors": [], "data": {"things": [{"data": {"name": "t1_madeup"}}]}},
    },
}
