"""Meta's side, made up: builds signed webhooks and records sends. It opens no socket."""

from __future__ import annotations

import hashlib
import hmac
import json


class WhatsappSimulator:
    """One business number. Content here is made up."""

    def __init__(self, app_secret: str = "made-up-app-secret", phone_number_id: str = "200") -> None:
        self.app_secret = app_secret
        self.phone_number_id = phone_number_id
        self.sent: list[dict] = []

    def signed(self, *values: dict) -> tuple[dict[str, str], bytes]:
        """One webhook with one entry per value, signed over the raw body."""
        body = json.dumps({
            "object": "whatsapp_business_account",
            "entry": [
                {"id": "100", "changes": [{"field": "messages", "value": value}]}
                for value in values
            ],
        }, ensure_ascii=False).encode()
        digest = hmac.new(self.app_secret.encode(), body, hashlib.sha256).hexdigest()
        return {"x-hub-signature-256": "sha256=" + digest}, body

    def value(self, phone_number_id: str = "", **fields: object) -> dict:
        return {
            "messaging_product": "whatsapp",
            "metadata": {"phone_number_id": phone_number_id or self.phone_number_id},
            **fields,
        }

    def message(
        self, identifier: str, when: int, text: str = "", *, sender: str = "15550000001",
        kind: str = "text", **extra: object,
    ) -> dict:
        message = {"from": sender, "id": identifier, "timestamp": str(when), "type": kind, **extra}
        if kind == "text":
            message["text"] = {"body": text}
        return self.value(
            contacts=[{"wa_id": sender, "profile": {"name": "Made Up"}}], messages=[message],
        )

    def status(self, identifier: str, state: str, effect_id: str = "", code: int = 0) -> dict:
        status: dict = {"id": identifier, "status": state, "timestamp": "1700000000"}
        if effect_id:
            status["biz_opaque_callback_data"] = effect_id
        if code:
            status["errors"] = [{"code": code, "title": "made up"}]
        return self.value(statuses=[status])

    def accept(self, document: dict) -> dict:
        """Take one send, as ``POST /messages`` would."""
        self.sent.append(document)
        return {"messaging_product": "whatsapp",
                "messages": [{"id": f"wamid.out-{len(self.sent)}"}]}
