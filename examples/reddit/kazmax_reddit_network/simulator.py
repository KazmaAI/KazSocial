"""Reddit in memory, as an HttpClientPort. No socket, and every word is made up."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

from kazmax.kernel.errors import ConfigError
from kazmax.modules.security.ports import OutboundResponse


class RedditSimulator:
    """Inbox, comment lookup, token renewal and replies."""

    def __init__(self, handle: str = "madeup_org", clock=None) -> None:
        import time

        self.clock = clock or time.time
        self.handle = handle
        self.comments: dict[str, dict] = {}
        self.inbox: list[str] = []
        self.sent: list[dict] = []
        self.requests: list = []
        self.tokens = 0
        self.expires_in = 3600
        self.remaining = 99
        self.reset = 600
        #: "lose": the comment is made and no answer comes back. "drop": nothing is made.
        #: A number: that status is answered and nothing is made.
        self.fail_send: object = None
        self._serial = 0

    def _add(self, fields: dict, kind: str) -> str:
        self._serial += 1
        name = f"{kind}_{self._serial:06d}"
        self.comments[name] = {
            "name": name, "created_utc": self.clock() + self._serial / 1000, "edited": False,
            "link_id": "t3_made", "parent_id": "t3_made", **fields,
        }
        return name

    def inject(self, text: str, author: str = "made_up_person", kind: str = "username_mention") -> str:
        name = self._add({"body": text, "author": author, "author_fullname": f"t2_{author}",
                          "type": kind}, "t1")
        self.inbox.insert(0, name)
        return name

    def inject_message(self, text: str, author: str = "made_up_person") -> str:
        name = self._add({"body": text, "author": author, "author_fullname": f"t2_{author}"}, "t4")
        self.inbox.insert(0, name)
        return name

    def edit(self, name: str, text: str) -> None:
        self.comments[name].update(body=text, edited=self.clock() + 1)

    def delete(self, name: str) -> None:
        self.comments[name].update(body="[deleted]", author="[deleted]")
        self.comments[name].pop("author_fullname", None)

    def remove(self, name: str) -> None:
        self.comments[name].update(body="[removed]")

    def _listing(self, names: list[str]) -> dict:
        return {"data": {"children": [
            {"kind": name[:2], "data": dict(self.comments[name])} for name in names]}}

    async def request(self, ctx, request) -> OutboundResponse:
        del ctx
        self.requests.append(request)
        url = urlsplit(request.url)
        query = {key: value[0] for key, value in parse_qs(url.query).items()}
        status, body = 200, {}
        if url.path == "/api/v1/access_token":
            self.tokens += 1
            body = {"access_token": f"made-up-access-{self.tokens}", "expires_in": self.expires_in}
        elif url.path == "/message/inbox":
            names = self.inbox
            if "after" in query:
                names = names[names.index(query["after"]) + 1:]
            body = self._listing(names[:int(query.get("limit", 25))])
        elif url.path == "/api/info":
            body = self._listing([n for n in query["id"].split(",") if n in self.comments])
        elif url.path.startswith("/user/"):
            body = self._listing([item["name"] for item in reversed(self.sent)])
        elif url.path == "/api/comment":
            form = {key: value[0] for key, value in parse_qs(request.body.decode()).items()}
            if isinstance(self.fail_send, int):
                status = self.fail_send
            elif self.fail_send == "drop":
                raise ConfigError("The request timed out.")
            else:
                name = self._add({"body": form["text"], "author": self.handle,
                                  "author_fullname": "t2_org"}, "t1")
                self.comments[name]["parent_id"] = form["thing_id"]
                self.sent.append(self.comments[name])
                if self.fail_send == "lose":
                    raise ConfigError("The request timed out.")
                body = {"json": {"errors": [], "data": {"things": [{"data": {"name": name}}]}}}
        else:
            status = 404
        return OutboundResponse(
            status=status, body=json.dumps(body).encode(),
            headers={"x-ratelimit-remaining": str(self.remaining), "x-ratelimit-reset": str(self.reset)})
