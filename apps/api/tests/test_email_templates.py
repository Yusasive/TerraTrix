"""Transactional emails: branded HTML with a plain-text fallback, safe with any user name."""

from __future__ import annotations

import pytest

from app.modules.identity.email import (
    Email,
    SmtpEmailSender,
    already_registered_email,
    password_reset_email,
    verification_email,
)

LINK = "https://app.test/verify-email?token=abc_123-XYZ"


@pytest.mark.parametrize(
    "message",
    [
        verification_email("a@example.com", "Ada", LINK, 48),
        already_registered_email("a@example.com", LINK),
        password_reset_email("a@example.com", LINK, 30),
    ],
    ids=["verification", "already registered", "password reset"],
)
def test_every_email_has_html_with_a_button_and_a_text_fallback(message: Email) -> None:
    assert message.html is not None
    assert f'href="{LINK}"' in message.html  # the button and the fallback link
    assert message.html.count(LINK) == 3  # button href, fallback href, fallback text
    assert f"\n{LINK}\n" in message.body  # plain text keeps the link on its own line


def test_a_name_cannot_inject_markup() -> None:
    message = verification_email("a@example.com", '<img src=x onerror="alert(1)">', LINK, 48)
    assert message.html is not None
    assert "<img" not in message.html
    assert "&lt;img src=x" in message.html


def test_the_smtp_message_is_multipart_with_dates_and_ids() -> None:
    sender = SmtpEmailSender(
        host="smtp.test", port=2525, from_address="TerraTrix <no-reply@terratrix.example>"
    )
    mail = sender.build(verification_email("a@example.com", "Ada", LINK, 48))
    assert mail.get_content_type() == "multipart/alternative"
    types = [part.get_content_type() for part in mail.iter_parts()]
    assert types == ["text/plain", "text/html"]
    assert mail["Date"]
    assert mail["Message-ID"].endswith("@terratrix.example>")
