"""Transactional email for sign-up and password reset.

Amazon SES is the production sender (ARCHITECTURE §4) and is added with the
deployment work. Until then local runs print messages to the console and tests
collect them in memory; a deployed environment refuses to start without a sender.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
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
