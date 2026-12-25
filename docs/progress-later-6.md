# later-6

Instagram's public reply names `conversations.reply` again. A gate rejects an import that hides a name brought from another place.

## What was built

- `REPLY` from the conversations ports is imported as `CONVERSATIONS_REPLY`. Instagram's own `REPLY` (`instagram_reply`) stays the key of a mention extra.
- A scan of every module-level name in `src` found two more that were bound twice, with two meanings. The circuit's allowed modes stay the set `_MODES`; the labels are `_MODE_WORDS`. The channel connect handler is no longer covered by the side-effect import of `kazsocial.api.connect` (`_connect_routes`).
- `tests/test_gates.py` rejects a module-level import in `src/kazsocial` that hides a name an earlier import brought from another place. A made-up file is the sample. The same place, an import inside a function, and the two sides of an if are not that mistake.
- Earlier on this branch: a private reply and a direct message share one helper, and the permit is read first.

## What holds

- `tests/test_gates.py`: 39 passed.
- `tests/test_send_path.py`: 17 passed.
- `tests/test_instagram_network.py`: 11 passed. `tests/test_messenger_network.py`: 11 passed. `tests/test_whatsapp_network.py`: 33 passed. `tests/test_meta_networks.py`: 7 passed. `tests/test_x_client_network.py`: 35 passed.
- The structure rules checked 26 and named none of this change.

## Still open

- Nothing from this repair.
