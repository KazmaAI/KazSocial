"""Reset and invitation mail over SMTP, TLS required, with the standard library."""

from __future__ import annotations

import asyncio
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from datetime import datetime, timezone
from urllib.parse import quote
from uuid import UUID

from kazsocial.kernel.base import Adapter, tenantless
from kazsocial.kernel.context import Actor, ActorKind, Context
from kazsocial.kernel.errors import ConfigError, DeliveryNotStarted, DeliveryUnknown
from kazsocial.kernel.i18n import Locale
from kazsocial.kernel.ids import TenantId, new_id
from kazsocial.modules.security.ports import parse_secret_uri

#: The platform organisation: the mail password belongs to the installation.
_PLATFORM = UUID("00000000-0000-7000-8000-000000000001")
_TIMEOUT_S = 20
#: One plain address: no space, no bracket, no list, no line break.
_ADDRESS = re.compile(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~.-]{1,64}@[A-Za-z0-9.-]{1,255}")

_RESET = {
    Locale.EN: ("Set your password", "Open this link within one hour to set your password:",
                "If you did not ask for it, ignore this message."),
    Locale.AR: ("ضبط كلمة المرور", "افتح هذا الرابط خلال ساعة لضبط كلمة المرور:",
                "إن لم تطلب ذلك فتجاهل هذه الرسالة."),
}
_INVITE = {
    Locale.EN: ("You are invited", "Set your password if you have none, sign in, then open this link:",
                "If you did not expect this, ignore this message."),
    Locale.AR: ("دعوة للانضمام", "اضبط كلمة المرور إن لم تكن لديك، ثم سجّل الدخول وافتح هذا الرابط:",
                "إن لم تكن تنتظر هذه الدعوة فتجاهلها."),
}


def _address(value: str) -> str:
    if not _ADDRESS.fullmatch(value):
        raise ConfigError("That address cannot be mailed. لا يمكن المراسلة على هذا العنوان.")
    return value


class SmtpMail(Adapter):
    """``InvitationMail`` and ``AccountMail``. Each mail holds both languages,
    the person's first.

    Config: ``host``, ``port``, ``security`` (``starttls`` or ``tls``),
    ``sender``, ``link_base`` (the https address of the web pages), optional
    ``username`` with ``password_ref`` and ``secrets`` (the vault), and ``users``
    to learn an invited person's language. A token travels after ``#``, which a
    browser sends to no server and no referrer. A mail is sent once.
    """

    option_id = "identity.mail.smtp"

    def _part(self, name: str):
        found = self.config.get(name)
        if not found:
            raise ConfigError(f"Mail has no '{name}'. البريد ينقصه '{name}'.")
        return found

    def _message(self, to: str, locale: Locale, words, link: str, note: str = "") -> EmailMessage:
        sender = _address(str(self._part("sender")))
        other = Locale.EN if locale is Locale.AR else Locale.AR
        blocks = []
        for language in (locale, other):
            _, lead, end = words[language]
            mark = "\u200f" if language is Locale.AR else ""
            blocks.append(f"{mark}{lead}\n\n{link}\n\n{mark}{end}")
        if note:
            blocks.insert(0, note)
        message = EmailMessage()
        message["From"] = sender
        message["To"] = _address(to)
        message["Subject"] = f"{words[locale][0]} / {words[other][0]}"
        message["Date"] = format_datetime(datetime.now(timezone.utc))
        message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[1])
        message["Auto-Submitted"] = "auto-generated"
        message.set_content("\n\n— — —\n\n".join(blocks) + "\n")
        return message

    def _link(self, page: str, token: str) -> str:
        base = str(self._part("link_base")).rstrip("/")
        if not base.startswith("https://"):
            raise ConfigError("Mail links use https. روابط البريد تستخدم https.")
        return f"{base}/{page}#token={quote(token, safe='')}"

    async def _password(self) -> str:
        ref, vault = self._part("password_ref"), self._part("secrets")
        ctx = Context(
            tenant_id=TenantId(_PLATFORM), actor=Actor(ActorKind.SYSTEM, new_id()),
            trace_id="mail",
        )
        return (await vault.resolve(ctx, parse_secret_uri(str(ref)))).reveal()

    async def _send(self, message: EmailMessage) -> None:
        security = str(self.config.get("security", "starttls"))
        if security not in ("starttls", "tls"):
            raise ConfigError("Mail needs TLS: starttls or tls. البريد يحتاج TLS.")
        host, port = str(self._part("host")), int(self._part("port"))
        username = str(self.config.get("username", ""))
        password = await self._password() if username else ""
        ours = str(self._part("sender")).rsplit("@", 1)[1]

        def deliver() -> None:
            context = ssl.create_default_context()
            handed_over = False
            try:
                if security == "tls":
                    server = smtplib.SMTP_SSL(
                        host, port, local_hostname=ours, timeout=_TIMEOUT_S, context=context)
                else:
                    server = smtplib.SMTP(host, port, local_hostname=ours, timeout=_TIMEOUT_S)
                with server:
                    if security == "starttls":
                        server.starttls(context=context)  # raises when not offered
                    if username:
                        server.login(username, password)
                    handed_over = True
                    server.send_message(message)
            except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused):
                raise DeliveryNotStarted("The mail was refused. رُفض البريد.") from None
            except Exception:
                # The server's words may hold the address, so none are passed on.
                if handed_over:
                    raise DeliveryUnknown(
                        "The mail may or may not have been sent. قد يكون البريد أُرسل وقد لا."
                    ) from None
                raise DeliveryNotStarted("The mail was not sent. لم يُرسل البريد.") from None

        await asyncio.to_thread(deliver)

    @tenantless
    async def password_reset(self, email: str, token: str, locale: Locale) -> None:
        await self._send(self._message(email, locale, _RESET, self._link("reset-password", token)))

    @tenantless
    async def invitation(self, email: str, token: str, locale: Locale, message: str) -> None:
        users = self.config.get("users")
        person = None if users is None else await users.find_by_email(email)
        if person is not None:
            locale = person.locale
        await self._send(self._message(
            email, locale, _INVITE, self._link("accept-invitation", token), message))
