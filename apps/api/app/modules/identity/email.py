"""Transactional email for sign-up and password reset.

SMTP is the production sender, so any provider works (Resend, Postmark, Brevo, SendGrid,
Mailgun...). Local runs print messages to the console and tests collect them in memory; a
deployed environment refuses to start without a sender. Messages carry single-use tokens, so
the SMTP sender never logs them.
"""

from __future__ import annotations

import asyncio
import html
import smtplib
import ssl
import sys
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr
from typing import Protocol


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str  # plain text: always sent, and what clients without HTML show
    html: str | None = None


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

    def build(self, message: Email) -> EmailMessage:
        mail = EmailMessage()
        mail["From"] = self.from_address
        mail["To"] = message.to
        mail["Subject"] = message.subject
        # Spam filters count missing Date and Message-ID against a message.
        mail["Date"] = formatdate(localtime=False)
        domain = parseaddr(self.from_address)[1].rpartition("@")[2] or None
        mail["Message-ID"] = make_msgid(domain=domain)
        mail.set_content(message.body)
        if message.html:
            mail.add_alternative(message.html, subtype="html")
        return mail

    def _send_sync(self, message: Email) -> None:
        mail = self.build(message)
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


# Brand colours from the brand guide. Email clients ignore CSS variables and most stylesheets, so
# the HTML below uses tables and inline styles only, and no images (often blocked by default).
_FOREST = "#174D3A"
_INK = "#202923"
_MUTED = "#5B6B62"
_LINE = "#E3E8E4"
_IVORY = "#F7F8F5"
_FONT = "'Fira Sans', 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


def _html(
    *, preheader: str, heading: str, lines: list[str], button: str, link: str, note: str
) -> str:
    """One branded layout for every message. `lines` and `note` are trusted template text;
    anything from a user (a name) is escaped by the caller."""
    url = html.escape(link, quote=True)
    paragraphs = "".join(
        f'<p style="margin:0 0 16px;font-size:16px;line-height:24px;color:{_INK};">{line}</p>'
        for line in lines
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light only">
<title>{html.escape(heading)}</title>
</head>
<body style="margin:0;padding:0;background:{_IVORY};">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;">{html.escape(preheader)}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{_IVORY};">
<tr><td align="center" style="padding:32px 16px;">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;font-family:{_FONT};">
    <tr><td style="padding:0 4px 20px;">
      <span style="display:inline-block;width:28px;height:28px;line-height:28px;border-radius:7px;background:{_FOREST};color:#ffffff;font-weight:700;font-size:16px;text-align:center;vertical-align:middle;">T</span>
      <span style="font-size:18px;font-weight:700;color:{_FOREST};vertical-align:middle;padding-left:8px;">TerraTrix</span>
    </td></tr>
    <tr><td style="background:#ffffff;border:1px solid {_LINE};border-radius:12px;padding:32px;">
      <h1 style="margin:0 0 16px;font-size:22px;line-height:30px;font-weight:700;color:{_INK};">{html.escape(heading)}</h1>
      {paragraphs}
      <table role="presentation" cellpadding="0" cellspacing="0" style="margin:8px 0 24px;">
        <tr><td style="border-radius:8px;background:{_FOREST};">
          <a href="{url}" style="display:inline-block;padding:13px 24px;font-size:16px;font-weight:600;color:#ffffff;text-decoration:none;border-radius:8px;">{html.escape(button)}</a>
        </td></tr>
      </table>
      <p style="margin:0 0 8px;font-size:13px;line-height:20px;color:{_MUTED};">If the button does not work, copy this link into your browser:</p>
      <p style="margin:0 0 24px;font-size:13px;line-height:20px;word-break:break-all;"><a href="{url}" style="color:{_FOREST};">{url}</a></p>
      <p style="margin:0;padding-top:16px;border-top:1px solid {_LINE};font-size:13px;line-height:20px;color:{_MUTED};">{note}</p>
    </td></tr>
    <tr><td style="padding:20px 4px 0;font-size:12px;line-height:18px;color:{_MUTED};">
      TerraTrix · Climate risk intelligence for agricultural lending in Nigeria.<br>
      You are receiving this because of an action on your TerraTrix account.
    </td></tr>
  </table>
</td></tr>
</table>
</body>
</html>"""


def verification_email(to: str, name: str, link: str, hours: int) -> Email:
    return Email(
        to=to,
        subject="Confirm your TerraTrix email address",
        body=(
            f"Hello {name},\n\nConfirm your email address to finish setting up TerraTrix:\n\n"
            f"{link}\n\nThis link expires in {hours} hours. If you did not sign up, ignore this email."
        ),
        html=_html(
            preheader="One click to finish setting up your TerraTrix account.",
            heading="Confirm your email address",
            lines=[
                f"Hello {html.escape(name)},",
                "Welcome to TerraTrix. Confirm your email address to finish setting up your account "
                "and start scoring farm locations for flood, drought and heat risk.",
            ],
            button="Confirm email address",
            link=link,
            note=f"This link expires in {hours} hours. If you did not sign up for TerraTrix, you "
            "can ignore this email; no account will be created.",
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
        html=_html(
            preheader="Someone tried to sign up with this email address.",
            heading="You already have an account",
            lines=[
                "Someone tried to sign up to TerraTrix with "
                f"<strong>{html.escape(to)}</strong>, which already has an account.",
                "If it was you, sign in as usual, or choose a new password if you have forgotten it.",
            ],
            button="Reset my password",
            link=reset_link,
            note="If it was not you, you can ignore this email. Your account and password have "
            "not changed.",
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
        html=_html(
            preheader=f"Choose a new password. The link expires in {minutes} minutes.",
            heading="Reset your password",
            lines=[
                "We received a request to reset the password for the TerraTrix account "
                f"<strong>{html.escape(to)}</strong>.",
                "Choose a new password with the button below. You will be signed out of other "
                "devices once it is saved.",
            ],
            button="Choose a new password",
            link=link,
            note=f"This link expires in {minutes} minutes and works once. If you did not ask for "
            "this, ignore this email: your password has not changed.",
        ),
    )
