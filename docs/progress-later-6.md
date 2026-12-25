# later-6

Instagram's private reply no longer calls a send method. The shared body is one helper, and the permit is read first.

## What was built

- `reply_privately` and `send_private` both call `_private_text`. Nothing outside the dispatcher calls `send_private`.
- `reply_privately` accepts only a permit for `instagram.private_reply`, and the recipient is always `comment_id`.
- `send_private` still sends `id` for `conversations.send_private`, and `comment_id` for `instagram.private_reply`.
- The adapter test `test_a_private_reply_refuses_a_direct_message_permit` was committed before the check. Without the check it returned done.

## What holds

- `tests/test_send_path.py`: 17 passed.
- `tests/test_gates.py`: 38 passed.
- `tests/test_instagram_network.py`, `tests/test_meta_networks.py` and `tests/test_answered_words.py`: 20 passed. Two failures are the same on the code before this change.
- `scripts/gen_guide_contracts.py --check` passed. The structure rules checked 26 and named none of this change.

## Still open

- `test_the_floors_tell_a_reply_from_a_private_one` and `test_a_hidden_comment_gets_no_reply` fail because `REPLY` from `instagram.ports` (`instagram_reply`) shadows `conversations.reply`. They failed the same way before this change, so they were left.
