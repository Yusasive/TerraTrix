"""Transactional email for sign-up and password reset.

SMTP is the production sender, so any provider works (Resend, Postmark, Brevo, SendGrid,
Mailgun...). Local runs print messages to the console and tests collect them in memory; a
deployed environment refuses to start without a sender. Messages carry single-use tokens, so
the SMTP sender never logs them.
"""

from __future__ import annotations

import asyncio
import smtplib
import ssl
import sys
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Protocol


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str


class EmailSender(Protocol):
    async def send(self, message: Email) -> None: ...


class ConsoleEmailSender:
    """Local development only: messages contain live tokens."""

    async def send(self, message: Email) -> None:
        print(
            f"\n--- email to {message.to}: {message.subject} ---\n{message.body}\n---\n",
            file=sys.stderr,
            flush=True,
        )


@dataclass(frozen=True)
class SmtpEmailSender:
    """Sends through an SMTP relay. Port 587 uses STARTTLS, 465 implicit TLS."""

    host: str
    port: int
    from_address: str
    username: str | None = None
    password: str | None = None
    timeout: float = 15.0

    def _send_sync(self, message: Email) -> None:
        mail = EmailMessage()
        mail["From"] = self.from_address
        mail["To"] = message.to
        mail["Subject"] = message.subject
        mail.set_content(message.body)
        context = ssl.create_default_context()
        if self.port == 465:
            server: smtplib.SMTP = smtplib.SMTP_SSL(
                self.host, self.port, timeout=self.timeout, context=context
            )
        else:
            server = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
        with server:
            if self.port != 465:
                server.starttls(context=context)
            if self.username:
                server.login(self.username, self.password or "")
            server.send_message(mail)

    async def send(self, message: Email) -> None:
        await asyncio.to_thread(self._send_sync, message)


@dataclass
class MemoryEmailSender:
    sent: list[Email] = field(default_factory=list)

    async def send(self, message: Email) -> None:
        self.sent.append(message)


def verification_email(to: str, name: str, link: str, hours: int) -> Email:
    return Email(
        to=to,
        subject="Confirm your TerraTrix email address",
        body=(
            f"Hello {name},\n\nConfirm your email address to finish setting up TerraTrix:\n\n"
            f"{link}\n\nThis link expires in {hours} hours. If you did not sign up, ignore this email."
        ),
    )


def already_registered_email(to: str, reset_link: str) -> Email:
    return Email(
        to=to,
        subject="You already have a TerraTrix account",
        body=(
            "Someone tried to sign up to TerraTrix with this email address, which already has "
            f"an account.\n\nIf it was you, sign in, or reset your password here:\n\n{reset_link}"
            "\n\nIf it was not you, you can ignore this email."
        ),
    )


def password_reset_email(to: str, link: str, minutes: int) -> Email:
    return Email(
        to=to,
        subject="Reset your TerraTrix password",
        body=(
            f"Use this link to choose a new password:\n\n{link}\n\nIt expires in {minutes} "
            "minutes and works once. If you did not ask for this, ignore this email: your "
            "password has not changed."
        ),
    )
