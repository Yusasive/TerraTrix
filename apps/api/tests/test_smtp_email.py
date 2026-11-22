"""SMTP sender, with a fake server connection (nothing leaves the machine)."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from typing import Any, ClassVar

import pytest
from pydantic import SecretStr

from app.core.config import Environment, Settings
from app.main import default_email_sender
from app.modules.identity.email import Email, SmtpEmailSender


class FakeSmtp:
    """Records what a real client would have done."""

    instances: ClassVar[list[FakeSmtp]] = []

    def __init__(self, host: str, port: int, **kwargs: Any) -> None:
        self.host, self.port, self.kwargs = host, port, kwargs
        self.calls: list[str] = []
        self.sent: list[EmailMessage] = []
        FakeSmtp.instances.append(self)

    def __enter__(self) -> FakeSmtp:
        return self

    def __exit__(self, *exc: object) -> None:
        self.calls.append("quit")

    def starttls(self, **kwargs: Any) -> None:
        self.calls.append("starttls")

    def login(self, user: str, password: str) -> None:
        self.calls.append(f"login:{user}:{password}")

    def send_message(self, message: EmailMessage) -> None:
        self.calls.append("send")
        self.sent.append(message)


@pytest.fixture(autouse=True)
def fake_smtp(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeSmtp.instances = []
    monkeypatch.setattr(smtplib, "SMTP", FakeSmtp)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSmtp)


MESSAGE = Email(to="officer@bank.example", subject="Confirm your email", body="Link: https://x")


async def test_starttls_on_587_logs_in_and_sends_plain_text() -> None:
    sender = SmtpEmailSender("smtp.example", 587, "no-reply@terratrix.io", "user", "secret")
    await sender.send(MESSAGE)
    (server,) = FakeSmtp.instances
    assert (server.host, server.port) == ("smtp.example", 587)
    assert server.calls == ["starttls", "login:user:secret", "send", "quit"]  # TLS before login
    mail = server.sent[0]
    assert mail["From"] == "no-reply@terratrix.io"
    assert mail["To"] == "officer@bank.example"
    assert mail["Subject"] == "Confirm your email"
    assert mail.get_content().strip() == "Link: https://x"


async def test_port_465_uses_implicit_tls_and_no_starttls() -> None:
    await SmtpEmailSender("smtp.example", 465, "a@b.example", "u", "p").send(MESSAGE)
    (server,) = FakeSmtp.instances
    assert "starttls" not in server.calls
    assert server.calls == ["login:u:p", "send", "quit"]


async def test_no_credentials_means_no_login() -> None:
    await SmtpEmailSender("relay.internal", 25, "a@b.example").send(MESSAGE)
    (server,) = FakeSmtp.instances
    assert not any(c.startswith("login") for c in server.calls)


async def test_a_refused_message_raises_instead_of_being_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(self: FakeSmtp, message: EmailMessage) -> None:
        raise smtplib.SMTPRecipientsRefused({})

    monkeypatch.setattr(FakeSmtp, "send_message", refuse)
    with pytest.raises(smtplib.SMTPRecipientsRefused):
        await SmtpEmailSender("smtp.example", 587, "a@b.example", "u", "p").send(MESSAGE)


def test_deployed_environment_requires_a_sender() -> None:
    base = {"env": Environment.STAGING, "jwt_private_key": SecretStr("x")}
    with pytest.raises(RuntimeError, match="no email sender"):
        default_email_sender(Settings(**base))
    with pytest.raises(RuntimeError, match="no email sender"):
        default_email_sender(Settings(**base, email_from="no-reply@terratrix.io"))  # no host


def test_deployed_environment_builds_the_sender_from_settings() -> None:
    sender = default_email_sender(
        Settings(
            env=Environment.STAGING,
            jwt_private_key=SecretStr("x"),
            email_from="no-reply@terratrix.io",
            smtp_host="smtp.example",
            smtp_port=465,
            smtp_user="apikey",
            smtp_password=SecretStr("s3cret"),
        )
    )
    assert isinstance(sender, SmtpEmailSender)
    assert (sender.host, sender.port, sender.username, sender.password) == (
        "smtp.example",
        465,
        "apikey",
        "s3cret",
    )
