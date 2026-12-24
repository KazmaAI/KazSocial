"""The values the module check uses. All made up. This network polls."""

ROWS = {"matrix_tokens": {"token_ref": "00000000-0000-7000-8000-0000000000aa"}}

HTTP_ANSWER = {
    "status": 200,
    "body": {"next_batch": "made-up-batch", "rooms": {}, "event_id": "$made-up",
             # The check answers every request with this one body.
             "joined": {"harbour-account": {}, "person-harbour": {}}},
    "headers": {},
}
