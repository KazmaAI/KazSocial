"""Mail: both languages, no injected header, TLS or nothing. No server is called;
every name and address is made up."""

from __future__ import annotations

import smtplib

import pytest

from kazsocial.kernel.errors import ConfigError, DeliveryNotStarted
from kazsocial.kernel.i18n import Locale
from kazsocial.modules.identity.adapters.mail_smtp import SmtpMail
from test_start import run

CONFIG = {
    "host": "mail.example.test", "port": 587, "sender": "no-reply@example.test",
    "link_base": "https://social.example.test",
}


class Server:
    sent: list = []
    offers_tls = True

    def __init__(self, *args, **kwargs) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self, context=None):
        if not self.offers_tls:
            raise smtplib.SMTPNotSupportedError("made up")

    def send_message(self, message):
        self.sent.append(message)


@pytest.fixture
def server(monkeypatch):
    Server.sent, Server.offers_tls = [], True
    monkeypatch.setattr(smtplib, "SMTP", Server)
    return Server


def test_a_mail_holds_both_languages_the_persons_first(server) -> None:
    run(SmtpMail(CONFIG).password_reset("a@example.test", "made-up-token", Locale.AR))
    message = server.sent[0]
    text = message.get_content()
    assert text.index("كلمة المرور") < text.index("set your password")
    assert "https://social.example.test/reset-password#token=made-up-token" in text
    assert message["Subject"].startswith("ضبط كلمة المرور / ")


def test_an_address_cannot_add_a_header(server) -> None:
    for address in ("a@example.test\r\nBcc: b@example.test", "a@example.test, b@example.test",
                    "<a@example.test>"):
        with pytest.raises(ConfigError):
            run(SmtpMail(CONFIG).password_reset(address, "made-up-token", Locale.EN))
    assert server.sent == []


def test_without_tls_nothing_is_sent(server) -> None:
    server.offers_tls = False
    with pytest.raises(DeliveryNotStarted):
        run(SmtpMail(CONFIG).password_reset("a@example.test", "made-up-token", Locale.EN))
    with pytest.raises(ConfigError):
        run(SmtpMail({**CONFIG, "security": "none"}).password_reset(
            "a@example.test", "made-up-token", Locale.EN))
    assert server.sent == []
