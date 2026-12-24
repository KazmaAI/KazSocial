"""An in-memory YouTube. It never opens a socket and every word in it is made up."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

from kazsocial.kernel.errors import ConfigError
from kazsocial.modules.security.ports import OutboundResponse


def _iso(at: datetime) -> str:
    return at.isoformat().replace("+00:00", "Z")


class YouTubeSimulator:
    """The token service, the revoke address and the few API calls the module makes."""

    def __init__(self) -> None:
        self.channels: dict[str, str] = {}
        self.tokens: dict[str, str] = {}
        self.revoked: set[str] = set()
        self.comments: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.inserted: list[str] = []
        self.page_size = 100
        self.generation = 0
        self.quota_out = False
        self.rate_limited = False
        self.disabled = False
        self.drop_next_answer = False
        self.expired: set[str] = set()
        self.clock: datetime | None = None
        self.default_channel = ""
        #: The module check sends made-up tokens and revokes them: accept them all.
        self.lenient = False
        #: Refuse the next page token once, as when the list moved under it.
        self.stale_once = False
        self.refused_tokens = 0
        self._serial = 0
        self._issued = 0

    def now(self) -> datetime:
        return self.clock or datetime.now(timezone.utc)

    def add_channel(self, channel_id: str, handle: str, refresh_token: str = "") -> None:
        self.channels[channel_id] = handle
        self.default_channel = self.default_channel or channel_id
        if refresh_token:
            self.tokens[refresh_token] = channel_id

    def add_comment(self, channel_id: str, author: str, text: str, *, parent: str = "",
                    comment_id: str = "", at: datetime | None = None) -> str:
        self._serial += 1
        comment_id = comment_id or f"c{self._serial}"
        at = at or self.now()
        self.comments[comment_id] = {
            "channel": channel_id, "parent": parent, "author": author, "text": text,
            "published": at, "updated": at, "status": "",
        }
        return comment_id

    def edit(self, comment_id: str, text: str) -> None:
        item = self.comments[comment_id]
        item["text"] = text
        item["updated"] = item["updated"] + timedelta(seconds=1)

    def delete(self, comment_id: str) -> None:
        self.comments.pop(comment_id, None)

    def resource(self, comment_id: str) -> dict:
        item = self.comments[comment_id]
        snippet = {
            "textOriginal": item["text"], "textDisplay": item["text"],
            "authorDisplayName": f"@{item['author']}",
            "authorChannelId": {"value": item["author"]},
            "publishedAt": _iso(item["published"]), "updatedAt": _iso(item["updated"]),
        }
        if item["parent"]:
            snippet["parentId"] = item["parent"]
        if item["status"]:
            snippet["moderationStatus"] = item["status"]
        return {"id": comment_id, "snippet": snippet}

    @staticmethod
    def _answer(status: int, body: object) -> OutboundResponse:
        return OutboundResponse(status=status, headers={}, body=json.dumps(body).encode())

    def _error(self, status: int, reason: str) -> OutboundResponse:
        return self._answer(status, {"error": {"code": status, "errors": [{"reason": reason}]}})

    async def request(self, ctx: object, request: object) -> OutboundResponse:
        del ctx
        parts = urlsplit(request.url)
        query = {key: values[0] for key, values in parse_qs(parts.query).items()}
        path = parts.path.rsplit("/", 1)[-1]
        self.calls.append((request.method, path))
        if path == "token":
            form = {k: v[0] for k, v in parse_qs(request.body.decode()).items()}
            refresh = form.get("refresh_token", "")
            if form.get("grant_type") == "authorization_code":
                refresh = f"refresh-{self.default_channel}"
                self.tokens[refresh] = self.default_channel
            if not self.lenient and (refresh in self.revoked or refresh not in self.tokens):
                return self._answer(400, {"error": "invalid_grant"})
            self._issued += 1
            access = f"access-{self._issued}|{self.tokens.get(refresh, self.default_channel)}"
            return self._answer(200, {
                "access_token": access, "expires_in": 3600, "refresh_token": refresh})
        if path == "revoke":
            self.revoked.add(parse_qs(request.body.decode())["token"][0])
            return self._answer(200, {})
        access = request.headers.get("authorization", "").removeprefix("Bearer ")
        if not access or access in self.expired:
            return self._error(401, "authError")
        channel = access.partition("|")[2] or self.default_channel
        if self.quota_out:
            return self._error(403, "quotaExceeded")
        if self.rate_limited:
            return self._error(403, "rateLimitExceeded")
        if path == "channels":
            return self._answer(200, {"items": [{"id": channel, "snippet": {
                "customUrl": f"@{self.channels.get(channel, 'harbour')}", "title": "Made up"}}]})
        if path == "commentThreads":
            return self._threads(query)
        if path == "comments" and request.method == "GET":
            return self._comments(query)
        if path == "comments":
            return self._insert(channel, json.loads(request.body)["snippet"])
        return self._error(404, "notFound")

    def _page(self, ids: list[str], query: dict[str, str]):
        size = min(int(query.get("maxResults", "20")), self.page_size)
        start = 0
        if "pageToken" in query:
            generation, _, start_text = query["pageToken"].partition(":")
            if self.stale_once or int(generation) != self.generation:
                self.stale_once = False
                self.refused_tokens += 1
                return None, ""
            start = int(start_text)
        token = f"{self.generation}:{start + size}" if start + size < len(ids) else ""
        return ids[start:start + size], token

    def _threads(self, query: dict[str, str]) -> OutboundResponse:
        if self.disabled:
            return self._error(403, "commentsDisabled")
        channel = query["allThreadsRelatedToChannelId"]
        tops = sorted(
            (key for key, item in self.comments.items()
             if item["channel"] == channel and not item["parent"] and not item["status"]),
            key=lambda key: (self.comments[key]["published"], key), reverse=True)
        page, token = self._page(tops, query)
        if page is None:
            return self._error(400, "invalidPageToken")
        items = []
        for top in page:
            replies = [k for k, v in self.comments.items() if v["parent"] == top and not v["status"]]
            items.append({
                "id": top,
                "snippet": {"topLevelComment": self.resource(top), "totalReplyCount": len(replies)},
                "replies": {"comments": [self.resource(k) for k in replies[-5:]]},
            })
        body = {"items": items}
        if token:
            body["nextPageToken"] = token
        return self._answer(200, body)

    def _comments(self, query: dict[str, str]) -> OutboundResponse:
        if "id" in query:
            ids = query["id"].split(",")
            if any(key not in self.comments for key in ids):
                return self._error(404, "commentNotFound")
            return self._answer(200, {"items": [self.resource(key) for key in ids]})
        found = [k for k, v in self.comments.items() if v["parent"] == query["parentId"]]
        page, token = self._page(found, query)
        body = {"items": [self.resource(k) for k in page or []]}
        if token:
            body["nextPageToken"] = token
        return self._answer(200, body)

    def _insert(self, channel: str, snippet: dict) -> OutboundResponse:
        parent = snippet["parentId"]
        if parent not in self.comments:
            return self._error(404, "parentCommentNotFound")
        reply = self.add_comment(
            self.comments[parent]["channel"], channel, snippet["textOriginal"], parent=parent)
        self.inserted.append(snippet["textOriginal"])
        if self.drop_next_answer:
            self.drop_next_answer = False
            raise ConfigError("The answer never arrived. لم يصل الجواب.")
        return self._answer(200, self.resource(reply))


def for_check_simulator() -> YouTubeSimulator:
    """The simulator the module check talks to, holding the ids the check sends."""
    sim = YouTubeSimulator()
    at = datetime.fromtimestamp(1700000000, timezone.utc)
    sim.clock = at
    sim.lenient = True
    sim.add_channel("harbour-account", "harbour")
    for comment_id in ("in_reply_to_external_id-harbour", "post-0", "post-1"):
        sim.add_comment(
            "harbour-account", "person-harbour", "A made-up comment.",
            comment_id=comment_id, at=at)
    return sim
