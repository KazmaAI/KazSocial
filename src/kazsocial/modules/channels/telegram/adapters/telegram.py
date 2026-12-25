"""Telegram, through the Telegram Bot API: a webhook with a secret-token header, inline keyboards and
callback queries for cards, getFile for files."""

from __future__ import annotations

import re
from collections.abc import Mapping

from kazsocial.kernel.base import Adapter
from kazsocial.kernel.context import Context
from kazsocial.kernel.errors import (
    ConfigError, DeliveryUnknown, KazSocialError, RefusedBeforeEffect,
)
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.channels.ports import (
    Button,
    ChannelConnection,
    ChannelPort,
    ChatInfo,
    ChatType,
    ChatUser,
    CommandSpec,
    ConnectionCheck,
    DeliveryReceipt,
    DeliveryState,
    FileRef,
    IncomingMessage,
    MessageKind,
    OutgoingCard,
    OutgoingFile,
    OutgoingMessage,
    RefusedByApp,
    SentMessage,
    TextFormat,
    WebhookReply,
)
from kazsocial.modules.security.ports import (
    SignatureEncoding,
    SignatureScheme,
    verify_signed_request,
)

#: Telegram's webhook check is a shared token, not a signature: the secret
#: itself in one header, no timestamp, nothing signed (setWebhook's
#: ``secret_token``, core.telegram.org/bots/api, read 17 Dec 2026).
WEBHOOK_SCHEME = SignatureScheme(
    shared_token=True,
    signature_header="X-Telegram-Bot-Api-Secret-Token",
    timestamp_header=None,
    message_id_header=None,
    signed="",
    signature_encoding=SignatureEncoding.TEXT,
    signature_prefix="",
    secret_encoding=SignatureEncoding.TEXT,
    secret_prefix="",
)


#: sendMessage and editMessageText take 1 to 4096 characters. UTF-16 units are
#: counted, which is never fewer than the characters.
_MESSAGE_MAX = 4096
_UPLOAD_MAX = 50 * 1024 * 1024
_DOWNLOAD_MAX = 20 * 1024 * 1024
#: Right-to-left mark: the line it starts reads right to left.
_RLM = "\u200f"
#: A button's reference: callback_data is 1 to 64 bytes. No space, so no sentence.
_REFERENCE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
#: A token is put into the request path, so nothing that would change the path.
_TOKEN = re.compile(r"[A-Za-z0-9_:-]+")
_WEBHOOK_SECRET = re.compile(r"[A-Za-z0-9_-]{1,256}")
_COMMAND = re.compile(r"[a-z0-9_]{1,32}")
_FILE_PATH = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_./-]*")
_MIME = re.compile(r"[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+")
_UNCLEAR = (
    "It is not known whether the chat app received this. "
    "لا يُعرف إن كان تطبيق المحادثة قد استلم هذا."
)


class TelegramChannel(Adapter, ChannelPort):
    """Telegram, through the Telegram Bot API.

    Read on 25 Dec 2026 (core.telegram.org/bots/api, Bot API 10.5 of 22 Nov 2026).
    A call is ``POST {base}/bot<token>/<method>`` with a JSON body. ``base`` is
    configuration: the real host is ``api.telegram.org``, and a test points it
    at 127.0.0.1. The response is ``ok`` and ``result``, or ``ok`` false with
    ``error_code`` and ``description``. The token is a vault reference. The
    HTTP client masks it in logs, exceptions, metric labels and repr.

    All text is sent without ``parse_mode``, so nothing in it is read as markup.
    Text over Telegram's limit goes as several messages; the sent id is then
    their ids joined by commas, the one with the buttons last.

    Receiving is by webhook only. ``send_file`` needs an object store given as
    ``objects`` in the configuration.
    """

    #: The object store ``send_file`` reads the bytes from.
    runtime_needs = {"objects": ("get",)}

    option_id = "channel.telegram"

    async def verify_webhook(self, headers: Mapping[str, str], body: bytes, secret: str) -> bool:
        """Telegram's webhook secret token, compared in constant time.

        Telegram sends the secret itself in ``X-Telegram-Bot-Api-Secret-Token``
        (setWebhook's ``secret_token``); it signs nothing. The scheme is data:
        a shared token, one header, no timestamp. Every failure is false.
        """
        return verify_signed_request(
            WEBHOOK_SCHEME, secret, headers, body, now=0.0, tolerance_s=0,
        )

    async def handshake(
        self, headers: Mapping[str, str], query: Mapping[str, str], body: bytes
    ) -> WebhookReply | None:
        del headers, query, body
        return None

    async def parse_webhook(self, headers: Mapping[str, str], body: bytes) -> tuple[IncomingMessage, ...]:
        import json
        from datetime import datetime, timezone

        del headers
        try:
            payload = json.loads(body.decode())
        except (UnicodeError, ValueError, RecursionError):
            return ()
        found = _incoming(payload, datetime.now(timezone.utc))
        return () if found is None else (found,)

    async def connect(self, ctx: Context, connection: ChannelConnection, webhook_url: str) -> ConnectionCheck:
        """getMe, then setWebhook with the secret token, for messages and button presses."""
        secret = await _webhook_secret(self, ctx, connection)
        if not secret:
            return _failed("The webhook secret is missing. سر الويب هوك غير موجود.")
        if _WEBHOOK_SECRET.fullmatch(secret) is None:
            return _failed(
                "The webhook secret must be 1 to 256 letters, digits, _ or -. "
                "يجب أن يكون سر الويب هوك من 1 إلى 256 حرفا لاتينيا أو رقما أو _ أو -."
            )
        if not webhook_url:
            return _failed(
                "Telegram is received by webhook: set the channel's address. "
                "يصل تيليجرام عبر الويب هوك: اضبط عنوان القناة."
            )
        try:
            identity = await _bot_identity(self, ctx, connection)
            await _call(self, ctx, connection, "setWebhook", {
                "url": webhook_url,
                "secret_token": secret,
                "allowed_updates": ["message", "callback_query"],
            })
        except RefusedBeforeEffect as exc:
            return _failed(exc.safe_message)
        return ConnectionCheck(ok=True, bot_identity=identity)

    async def disconnect(self, ctx: Context, connection: ChannelConnection) -> None:
        await _call(self, ctx, connection, "deleteWebhook", {})

    async def health(self, ctx: Context, connection: ChannelConnection) -> ConnectionCheck:
        """The token works and a webhook is registered. Both are reads."""
        try:
            identity = await _bot_identity(self, ctx, connection)
            info = await _call(self, ctx, connection, "getWebhookInfo", {}, read=True)
        except (RefusedBeforeEffect, ConfigError) as exc:
            return _failed(exc.safe_message)
        if not _field(info, "url"):
            return ConnectionCheck(ok=False, bot_identity=identity, problems=(
                "No webhook is registered. لا يوجد ويب هوك مسجّل.",
            ))
        problems = ()
        if _field(info, "last_error_message"):
            # Telegram's own words are outside text: only the fact is told.
            problems = (
                "Telegram reports a failed webhook delivery. "
                "يبلّغ تيليجرام عن فشل في تسليم الويب هوك.",
            )
        return ConnectionCheck(ok=True, bot_identity=identity, problems=problems)

    async def start_receiving(self, ctx: Context, connection: ChannelConnection) -> None:
        """Long polling is not built: nothing in the core takes polled updates."""
        raise RefusedBeforeEffect(
            "Telegram is received by webhook only. يُستقبل تيليجرام عبر الويب هوك فقط.",
            reason="not_supported",
        )

    async def stop_receiving(self, ctx: Context, connection: ChannelConnection) -> None:
        """No poll is ever started, so there is nothing to stop."""

    async def register_commands(
        self, ctx: Context, connection: ChannelConnection, commands: tuple[CommandSpec, ...]
    ) -> None:
        """setMyCommands, in English by default and in Arabic for ``ar``. All are checked first."""
        if len(commands) > 100 or any(
            _COMMAND.fullmatch(item.name) is None
            or not all(1 <= len(text) <= 256 for text in (item.description.en, item.description.ar))
            for item in commands
        ):
            raise _refusal(
                "Telegram would refuse these commands. سيرفض تيليجرام هذه الأوامر.",
            )
        calls = []
        for locale, extra in ((Locale.EN, {}), (Locale.AR, {"language_code": "ar"})):
            listed = [
                {"command": item.name, "description": item.description.text(locale)}
                for item in commands
            ]
            calls.append(("setMyCommands", {"commands": listed, **extra}))
        await _in_turn(self, ctx, connection, calls)

    async def send_message(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, message: OutgoingMessage
    ) -> SentMessage:
        if message.text_format is not TextFormat.PLAIN:
            raise _refusal("Only plain text is sent to Telegram. يُرسل إلى تيليجرام النص العادي فقط.")
        first: dict = {"chat_id": chat_id}
        if message.thread_ref is not None:
            first["message_thread_id"] = _number(message.thread_ref)
        last: dict = {}
        if message.buttons:
            last["reply_markup"] = _keyboard(message.buttons)
        reply = {}
        if message.reply_to is not None:
            reply["reply_parameters"] = {"message_id": _number(message.reply_to)}
        if message.silent:
            first["disable_notification"] = True
        parts = _parts(message.text, message.locale)
        calls = []
        for index, part in enumerate(parts):
            payload = {**first, "text": part, **(reply if index == 0 else {})}
            if index == len(parts) - 1:
                payload.update(last)
            calls.append(("sendMessage", payload))
        return await _sent(self, ctx, connection, chat_id, calls, message.thread_ref)

    async def send_card(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, card: OutgoingCard
    ) -> SentMessage:
        """The card as text, with its buttons on the last message."""
        parts = _card_parts(card)
        keyboard = _keyboard(card.buttons)
        calls = [("sendMessage", {"chat_id": chat_id, "text": part}) for part in parts]
        calls[-1][1]["reply_markup"] = keyboard
        return await _sent(self, ctx, connection, chat_id, calls)

    async def update_card(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, card: OutgoingCard
    ) -> None:
        """Every message of the old card is rewritten, so none keeps its words."""
        await _rewrite(
            self, ctx, connection, chat_id, external_id, _card_parts(card), _keyboard(card.buttons),
        )

    async def edit_message(
        self,
        ctx: Context,
        connection: ChannelConnection,
        chat_id: str,
        external_id: str,
        message: OutgoingMessage,
    ) -> None:
        if message.text_format is not TextFormat.PLAIN:
            raise _refusal("Only plain text is sent to Telegram. يُرسل إلى تيليجرام النص العادي فقط.")
        await _rewrite(
            self, ctx, connection, chat_id, external_id,
            _parts(message.text, message.locale), _keyboard(message.buttons),
        )

    async def delete_message(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str
    ) -> None:
        """deleteMessage. A message already gone is done; Telegram refuses one over 48 hours old."""
        calls = [
            ("deleteMessage", {"chat_id": chat_id, "message_id": number})
            for number in _numbers(external_id)
        ]
        await _in_turn(self, ctx, connection, calls, done_on=("message to delete not found",))

    async def acknowledge(
        self, ctx: Context, connection: ChannelConnection, callback_ref: str, text: str | None = None
    ) -> None:
        """answerCallbackQuery: the press stops waiting, and *text* is shown to the presser."""
        payload = {"callback_query_id": callback_ref}
        if text:
            payload["text"] = text[:200]  # the Bot API's limit
        await _call(self, ctx, connection, "answerCallbackQuery", payload)

    async def send_file(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, file: OutgoingFile
    ) -> SentMessage:
        """sendDocument, up to 50 MB, with a caption up to 1024 characters."""
        import re
        from uuid import uuid4

        objects = self.config.get("objects")
        if objects is None:
            raise _refusal("No file store is configured. لا متجر ملفات معدّا.")
        if _units(file.caption) > 1024:
            raise _refusal("The caption is too long for Telegram. التعليق أطول مما يقبله تيليجرام.")
        try:
            data = await objects.get(ctx, file.object_ref)
        except Exception as exc:
            raise _refusal("The file could not be read. تعذّرت قراءة الملف.") from exc
        if len(data) > _UPLOAD_MAX:
            raise _refusal("The file is over 50 MB. الملف أكبر من 50 ميجابايت.")
        name = re.sub(r'[\x00-\x1f"\\/]', "", file.name) or "file"
        kind = file.mime_type if _MIME.fullmatch(file.mime_type) else "application/octet-stream"
        boundary = uuid4().hex
        fields = {"chat_id": chat_id, **({"caption": file.caption} if file.caption else {})}
        body = b"".join(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
            for key, value in fields.items()
        ) + (
            f'--{boundary}\r\nContent-Disposition: form-data; name="document"; '
            f'filename="{name}"\r\nContent-Type: {kind}\r\n\r\n'.encode()
            + data + f"\r\n--{boundary}--\r\n".encode()
        )
        result = await _call(
            self, ctx, connection, "sendDocument", None,
            body=body, content_type=f"multipart/form-data; boundary={boundary}",
        )
        return SentMessage(external_id=_message_id(result), chat_id=chat_id)

    @classmethod
    def for_check(cls) -> dict[str, object]:
        """The module's stand-in answers for Telegram in the module check."""
        from ..fixtures import check_doubles

        return check_doubles()

    async def download_file(
        self, ctx: Context, connection: ChannelConnection, file: FileRef, max_bytes: int
    ) -> bytes:
        """getFile, then the file itself. Telegram gives bots at most 20 MB."""
        limit = min(max_bytes, _DOWNLOAD_MAX)
        too_large = "The file is too large. الملف أكبر من المسموح."
        if limit <= 0 or file.size > limit:
            raise _refusal(too_large)
        found = await _call(self, ctx, connection, "getFile", {"file_id": file.external_id}, read=True)
        path = _field(found, "file_path")
        size = _field(found, "file_size")
        # The path is Telegram's text and goes into an address: only a plain one.
        if not isinstance(path, str) or _FILE_PATH.fullmatch(path) is None or ".." in path:
            raise _refusal("The file could not be fetched. تعذّر جلب الملف.")
        if isinstance(size, int) and size > limit:
            raise _refusal(too_large)
        request = await _request(
            self, ctx, connection, "GET", "file/", path, max_bytes=limit, delivers_nothing=True,
        )
        response = await _exchange(self, ctx, request)
        if response.status != 200 or len(response.body) > limit:
            raise _refusal("The file could not be fetched. تعذّر جلب الملف.")
        return response.body

    async def send_typing(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> None:
        await _call(self, ctx, connection, "sendChatAction", {"chat_id": chat_id, "action": "typing"})

    async def react(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, emoji: str
    ) -> None:
        """setMessageReaction on the last message of *external_id*. Telegram picks the emoji it takes."""
        await _call(self, ctx, connection, "setMessageReaction", {
            "chat_id": chat_id,
            "message_id": _numbers(external_id)[-1],
            "reaction": [{"type": "emoji", "emoji": emoji}],
        })

    async def start_thread(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str, title: str
    ) -> str:
        """A forum topic. Telegram has no thread under one message, so *external_id* is not used."""
        if not 1 <= _units(title) <= 128 or not title.strip():
            raise _refusal("A topic name is 1 to 128 characters. اسم الموضوع من 1 إلى 128 حرفا.")
        result = await _call(self, ctx, connection, "createForumTopic", {
            "chat_id": chat_id, "name": title,
        })
        thread = _id(_field(result, "message_thread_id"))
        if not thread:
            raise DeliveryUnknown(_UNCLEAR)
        return thread

    async def open_direct_chat(self, ctx: Context, connection: ChannelConnection, chat_user_id: str) -> str:
        """A bot cannot write first. A private chat exists only once the person wrote to it."""
        found = await _private_chat(self, ctx, connection, chat_user_id)
        return _id(_field(found, "id"))

    async def chat_info(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> ChatInfo:
        found = await _call(self, ctx, connection, "getChat", {"chat_id": chat_id}, read=True)
        if not _id(_field(found, "id")):
            raise _refusal("Telegram did not say what this chat is. لم يذكر تيليجرام ما هذه المحادثة.")
        title = _field(found, "title") or _field(found, "first_name")
        return ChatInfo(
            chat_id=_id(_field(found, "id")), chat_type=_chat_type(found),
            title=title if isinstance(title, str) else "",
        )

    async def user_info(self, ctx: Context, connection: ChannelConnection, chat_user_id: str) -> ChatUser:
        """Read from the private chat with them: the Bot API has no other way."""
        found = await _private_chat(self, ctx, connection, chat_user_id)
        names = (_field(found, "first_name"), _field(found, "last_name"))
        handle = _field(found, "username")
        return ChatUser(
            user_id=_id(_field(found, "id")),
            display_name=" ".join(name for name in names if isinstance(name, str)),
            handle=handle if isinstance(handle, str) else "",
        )

    async def delivery_status(
        self, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str
    ) -> DeliveryReceipt:
        """The Bot API has no status query, so the answer is always unknown. No call is made."""
        from datetime import datetime, timezone

        return DeliveryReceipt(
            external_id=external_id, state=DeliveryState.UNKNOWN, at=datetime.now(timezone.utc),
            detail="Telegram cannot tell. لا يستطيع تيليجرام الإخبار.",
        )

    async def leave_chat(self, ctx: Context, connection: ChannelConnection, chat_id: str) -> None:
        await _call(self, ctx, connection, "leaveChat", {"chat_id": chat_id})


def _field(value: object, *names: str) -> object:
    """The nested field, or None when any step of the way is not an object."""
    for name in names:
        if not isinstance(value, dict):
            return None
        value = value.get(name)
    return value


def _id(value: object) -> str:
    """A Telegram identifier: a number or a string. Anything else is empty."""
    if isinstance(value, bool) or not isinstance(value, int | str):
        return ""
    return str(value)


def _chat_type(chat: object) -> ChatType:
    """Only ``private`` is a chat that one person reads.

    A group, a supergroup, a channel, and a kind that is missing or unknown are
    not: a link code typed there never makes it anybody's private chat.
    """
    kind = _field(chat, "type")
    if kind == "private":
        return ChatType.DIRECT
    return ChatType.CHANNEL if kind == "channel" else ChatType.GROUP


def _incoming(payload: object, now) -> IncomingMessage | None:
    """The message or button press in one update, or None for any other shape."""
    query = _field(payload, "callback_query")
    if query is not None:
        chat = _id(_field(query, "message", "chat", "id"))
        sender = _id(_field(query, "from", "id"))
        press = _id(_field(query, "id"))
        data = _field(query, "data")
        if not (chat and sender and press and isinstance(data, str)):
            return None
        return IncomingMessage(
            kind=MessageKind.BUTTON_PRESS, chat_id=chat,
            chat_type=_chat_type(_field(query, "message", "chat")),
            sender_id=sender, external_id=press, received_at=now,
            button_payload=data, callback_ref=press,
        )
    chat = _id(_field(payload, "message", "chat", "id"))
    sender = _id(_field(payload, "message", "from", "id"))
    number = _id(_field(payload, "message", "message_id"))
    text = _field(payload, "message", "text")
    if not (chat and sender and number and isinstance(text, str)):
        return None
    return IncomingMessage(
        kind=MessageKind.TEXT, chat_id=chat,
        chat_type=_chat_type(_field(payload, "message", "chat")),
        sender_id=sender, external_id=number, received_at=now, text=text,
    )


def _refusal(message: str, reason: str = "not_sendable") -> RefusedBeforeEffect:
    """Refused here, before any request left."""
    return RefusedBeforeEffect(message, reason=reason)


def _failed(problem: str) -> ConnectionCheck:
    return ConnectionCheck(ok=False, problems=(problem,))


def _number(value: str) -> int:
    """A Telegram message or topic number."""
    if not (isinstance(value, str) and value.isascii() and value.isdigit()):
        raise _refusal("This is not a Telegram message. هذه ليست رسالة تيليجرام.")
    return int(value)


def _numbers(external_id: str) -> list[int]:
    """The message numbers of one send, in order."""
    return [_number(part) for part in str(external_id).split(",")]


def _units(text: str) -> int:
    """Length in UTF-16 code units. It is never less than the count of characters."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _split(text: str, limit: int) -> list[str]:
    """*text* in pieces within *limit*, cut at a line or a space where one is near."""
    import unicodedata

    parts = []
    while _units(text) > limit:
        cut, used = 0, 0
        while used + _units(text[cut]) <= limit:
            used += _units(text[cut])
            cut += 1
        near = max(text.rfind("\n", 0, cut), text.rfind(" ", 0, cut))
        if near > cut // 2:
            cut = near
        else:  # never between a letter and its marks
            while cut > 1 and unicodedata.combining(text[cut]):
                cut -= 1
        parts.append(text[:cut])
        text = text[cut:]
    parts.append(text)
    return [part.strip() for part in parts if part.strip()]


def _parts(text: str, locale: Locale) -> list[str]:
    """The messages *text* goes as. Arabic lines start right-to-left, whatever their first letter."""
    if not text.strip():
        raise _refusal("There is nothing to send. لا شيء لإرساله.")
    if locale is not Locale.AR:
        return _split(text, _MESSAGE_MAX)
    marked = "\n".join(_RLM + line if line.strip() else line for line in text.split("\n"))
    return [
        part if part.startswith(_RLM) else _RLM + part
        for part in _split(marked, _MESSAGE_MAX - 1)
    ]


def _card_parts(card: OutgoingCard) -> list[str]:
    lines = [card.title, card.body, *(f"{name}: {value}" for name, value in card.facts)]
    if not card.buttons:
        lines.append(card.text_fallback)
    return _parts("\n".join(line for line in lines if line), card.locale)


def _keyboard(buttons: tuple[Button, ...]) -> dict:
    """One button a row. A button carries a short opaque reference and nothing else."""
    for button in buttons:
        if button.url is not None or _REFERENCE.fullmatch(button.payload) is None:
            raise _refusal(
                "A button carries only a short reference. لا يحمل الزر إلا مرجعا قصيرا.",
            )
    return {"inline_keyboard": [
        [{"text": button.label, "callback_data": button.payload}] for button in buttons
    ]}


def _message_id(result: object) -> str:
    """The new message's id. Without one it is not known what arrived."""
    number = _id(_field(result, "message_id"))
    if not number:
        raise DeliveryUnknown(_UNCLEAR)
    return number


async def _in_turn(
    adapter, ctx: Context, connection: ChannelConnection, calls: list, *, done_on: tuple = (),
) -> list:
    """Each call once, in order. After the first, a failure leaves the whole send unknown."""
    results = []
    for method, payload in calls:
        try:
            results.append(await _call(adapter, ctx, connection, method, payload, done_on=done_on))
        except Exception as exc:
            if not results:
                raise
            # Something already changed, so this is not a refusal and is never sent again.
            raise DeliveryUnknown(_UNCLEAR) from exc
    return results


async def _sent(
    adapter, ctx: Context, connection: ChannelConnection, chat_id: str, calls: list,
    thread_ref: str | None = None,
) -> SentMessage:
    ids: list[str] = []
    for method, payload in calls:
        try:
            ids.append(_message_id(await _call(adapter, ctx, connection, method, payload)))
        except Exception as exc:
            if not ids:
                raise
            raise DeliveryUnknown(_UNCLEAR) from exc
    return SentMessage(external_id=",".join(ids), chat_id=chat_id, thread_ref=thread_ref)


async def _rewrite(
    adapter, ctx: Context, connection: ChannelConnection, chat_id: str, external_id: str,
    parts: list[str], keyboard: dict,
) -> None:
    """Put *parts* into the last messages of *external_id* and blank the earlier ones."""
    numbers = _numbers(external_id)
    if len(parts) > len(numbers):
        raise _refusal("The new text is too long for this message. النص الجديد أطول من هذه الرسالة.")
    spare = len(numbers) - len(parts)
    texts = ["…"] * spare + parts
    calls = [
        ("editMessageText", {
            "chat_id": chat_id, "message_id": number, "text": text,
            "reply_markup": keyboard if index == len(numbers) - 1 else {"inline_keyboard": []},
        })
        for index, (number, text) in enumerate(zip(numbers, texts))
    ]
    # It already says this, or a person removed it: nothing is left to change.
    await _in_turn(
        adapter, ctx, connection, calls,
        done_on=("message is not modified", "message to edit not found"),
    )


async def _bot_identity(adapter, ctx: Context, connection: ChannelConnection) -> str:
    me = await _call(adapter, ctx, connection, "getMe", {}, read=True)
    if not _id(_field(me, "id")):
        raise _refusal("Telegram did not name the bot. لم يذكر تيليجرام اسم البوت.")
    name = _field(me, "username")
    return name if isinstance(name, str) and name else _id(_field(me, "id"))


async def _private_chat(adapter, ctx: Context, connection: ChannelConnection, chat_user_id: str):
    found = await _call(adapter, ctx, connection, "getChat", {"chat_id": chat_user_id}, read=True)
    if _chat_type(found) is not ChatType.DIRECT or not _id(_field(found, "id")):
        raise _refusal("There is no private chat with this person. لا محادثة خاصة مع هذا الشخص.")
    return found


async def _request(
    adapter, ctx: Context, connection: ChannelConnection, verb: str, prefix: str, tail: str, *,
    body: bytes | None = None, content_type: str = "", max_bytes: int = 10 * 1024 * 1024,
    delivers_nothing: bool = False,
):
    """``{base}/{prefix}bot<token>/{tail}``. Every failure here is before anything leaves."""
    from urllib.parse import urlsplit

    from kazsocial.modules.security.ports import OutboundRequest

    try:
        if adapter.config.get("http") is None:
            raise ConfigError("The HTTP client is not configured. عميل HTTP غير مهيأ.")
        base = str(adapter.config.get("base_url", "")).rstrip("/")
        parsed = urlsplit(base)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ConfigError("The channel address is not set. عنوان القناة غير محدد.")
        token = await _token(adapter, ctx, connection)
        return OutboundRequest(
            method=verb,
            url=f"{base}/{prefix}bot{token}/{tail}",
            headers={"content-type": content_type} if content_type else {},
            body=body,
            timeout_s=float(adapter.config.get("timeout_s", 30)),
            max_bytes=max_bytes,
            allow_http=parsed.scheme == "http",
            allow_private=bool(adapter.config.get("allow_private", False)),
            delivers_nothing=delivers_nothing,
        )
    except Exception as exc:
        raise RefusedBeforeEffect(
            "Nothing was sent: the channel is not ready. لم يُرسل شيء: القناة غير جاهزة.",
            reason="channel_not_ready",
        ) from exc


async def _exchange(adapter, ctx: Context, request):
    """One request, once. A fault of the client's own may name the address, so it is dropped."""
    try:
        return await adapter.config["http"].request(ctx, request)
    except KazSocialError:
        raise
    except Exception:
        raise DeliveryUnknown(_UNCLEAR) from None


async def _call(
    adapter, ctx: Context, connection: ChannelConnection, method: str, payload: dict | None,
    *, done_on: tuple = (), read: bool = False, body: bytes | None = None,
    content_type: str = "application/json",
):
    """POST one Bot API method. The token is in the path, and the client masks it."""
    import json

    if body is None:
        body = json.dumps(payload).encode()
    request = await _request(
        adapter, ctx, connection, "POST", "", method,
        body=body, content_type=content_type, delivers_nothing=read,
    )
    response = await _exchange(adapter, ctx, request)
    # Telegram answered and did nothing: too many requests, or a token or
    # address that an administrator can still put right.
    if response.status in (401, 404, 429):
        raise RefusedBeforeEffect(
            "The chat app refused the send for now. رفض تطبيق المحادثة الإرسال الآن.",
            reason="chat_refused_for_now",
        )
    try:
        data = json.loads(response.body.decode())
    except (UnicodeError, ValueError, RecursionError):
        raise DeliveryUnknown(_UNCLEAR) from None
    if response.status == 400 and isinstance(data, dict) and any(
        said in str(data.get("description", "")) for said in done_on
    ):
        return None
    # A bad request or a blocked bot: the same call would be refused again.
    if response.status in (400, 403) and isinstance(data, dict) and data.get("ok") is False:
        raise RefusedByApp(
            "The chat app refused the send. رفض تطبيق المحادثة الإرسال.",
            reason="chat_refused",
        )
    # Anything else that is not a clear success may have been delivered.
    if response.status >= 400 or not isinstance(data, dict) or not data.get("ok"):
        raise DeliveryUnknown(_UNCLEAR)
    return data.get("result")


async def _reveal(vault, ctx: Context, ref: str) -> object:
    """The value behind *ref*. ``SecretStorePort`` has ``resolve`` and no ``reveal``."""
    resolve = getattr(vault, "resolve", None)
    if resolve is None:
        return await vault.reveal(ref)
    from kazsocial.modules.security.ports import parse_secret_uri

    return (await resolve(ctx, parse_secret_uri(ref))).reveal()


async def _webhook_secret(adapter, ctx: Context, connection: ChannelConnection) -> str:
    """The configured webhook secret, or empty when it is missing."""
    ref = connection.secret_refs.get("webhook_secret", "")
    vault = adapter.config.get("secrets")
    if not ref or vault is None:
        return ""
    revealed = await _reveal(vault, ctx, ref)
    if not isinstance(revealed, str) or not revealed.strip():
        return ""
    return revealed


async def _token(adapter, ctx: Context, connection: ChannelConnection) -> str:
    ref = connection.secret_refs.get("bot_token", "")
    vault = adapter.config.get("secrets")
    if vault is None or not ref:
        raise ConfigError("The channel secret is missing. سر القناة غير موجود.")
    revealed = await _reveal(vault, ctx, ref)
    if not isinstance(revealed, str) or _TOKEN.fullmatch(revealed) is None:
        raise ConfigError("The channel secret is missing or malformed. سر القناة غير موجود أو غير صحيح.")
    return revealed
