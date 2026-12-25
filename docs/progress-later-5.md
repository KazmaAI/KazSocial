# later-5

Repair of the module check's made-up address. Nothing new was built.

## What was repaired

- The check sent `person-harbour` to every person-addressed network. WhatsApp accepts only a user id or a phone number, so `send_private` refused with no recipient before it looked at a template. The adapter was left as it is.
- A module may declare one made-up address as `fixtures.ADDRESS`. The check sends that on the one role the module addresses, and sends from the account `SIGNED_WEBHOOK` names. A module that declares none is still sent `person-harbour`, `thread-harbour` and `harbour-account`.
- A send that returns a refusal and sends nothing still fails, including for a module that declares an address.

## What holds

- Messenger, Instagram and X declare no address, so the check still sends them the harbour ids.
- WhatsApp declares `SA.1000000000000000001`, and the account is the phone number id its signed webhook already names.

## Still open

- Nothing from this repair.
