"""Transactional email for sign-up and password reset.

Amazon SES is the production sender (ARCHITECTURE §4). Local runs print messages to the
console and tests collect them in memory; a deployed environment refuses to start without
a sender. Messages carry single-use tokens, so they are never logged by the SES sender.
"""

from __future__ import annotations

import asyncio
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


class SesClient(Protocol):
    """The one boto3 SES v2 call used (boto3 clients are untyped)."""

    def send_email(self, **kwargs: object) -> dict[str, object]: ...


@dataclass(frozen=True)
class SesEmailSender:
    """Amazon SES v2. `from_address` must be a verified identity (a domain or an address)."""

    from_address: str
    client: SesClient
    configuration_set: str | None = None

    def _send_sync(self, message: Email) -> None:
        params: dict[str, object] = {
            "FromEmailAddress": self.from_address,
            "Destination": {"ToAddresses": [message.to]},
            "Content": {
                "Simple": {
                    "Subject": {"Data": message.subject, "Charset": "UTF-8"},
                    "Body": {"Text": {"Data": message.body, "Charset": "UTF-8"}},
                }
            },
        }
        if self.configuration_set:
            params["ConfigurationSetName"] = self.configuration_set
        self.client.send_email(**params)

    async def send(self, message: Email) -> None:
        await asyncio.to_thread(self._send_sync, message)


def ses_sender(
    from_address: str, region: str | None = None, configuration_set: str | None = None
) -> SesEmailSender:
    """A sender on a real boto3 client (credentials come from the task role)."""
    import boto3  # imported lazily: only deployed environments need it

    return SesEmailSender(
        from_address, boto3.client("sesv2", region_name=region), configuration_set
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
