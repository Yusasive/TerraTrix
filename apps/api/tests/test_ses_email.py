"""Amazon SES sender (M1-C1 follow-up for deployment), checked with botocore's Stubber."""

from __future__ import annotations

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.stub import Stubber

from app.core.config import Environment, Settings
from app.main import default_email_sender
from app.modules.identity.email import Email, SesEmailSender


def _client() -> boto3.client:  # type: ignore[valid-type]
    return boto3.client(
        "sesv2",
        region_name="af-south-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )


async def test_sends_a_plain_text_message_from_the_verified_identity() -> None:
    client = _client()
    sender = SesEmailSender("no-reply@terratrix.io", client)
    message = Email(to="officer@bank.example", subject="Confirm your email", body="Link: https://x")
    with Stubber(client) as stub:
        stub.add_response(
            "send_email",
            {"MessageId": "abc"},
            {
                "FromEmailAddress": "no-reply@terratrix.io",
                "Destination": {"ToAddresses": ["officer@bank.example"]},
                "Content": {
                    "Simple": {
                        "Subject": {"Data": "Confirm your email", "Charset": "UTF-8"},
                        "Body": {"Text": {"Data": "Link: https://x", "Charset": "UTF-8"}},
                    }
                },
            },
        )
        await sender.send(message)
        stub.assert_no_pending_responses()


async def test_configuration_set_is_passed_when_set() -> None:
    client = _client()
    sender = SesEmailSender("no-reply@terratrix.io", client, configuration_set="tt-staging")
    with Stubber(client) as stub:
        stub.add_response(
            "send_email",
            {"MessageId": "abc"},
            {
                "FromEmailAddress": "no-reply@terratrix.io",
                "Destination": {"ToAddresses": ["a@b.example"]},
                "Content": {
                    "Simple": {
                        "Subject": {"Data": "s", "Charset": "UTF-8"},
                        "Body": {"Text": {"Data": "b", "Charset": "UTF-8"}},
                    }
                },
                "ConfigurationSetName": "tt-staging",
            },
        )
        await sender.send(Email(to="a@b.example", subject="s", body="b"))


async def test_a_rejected_message_raises_instead_of_being_dropped() -> None:
    client = _client()
    sender = SesEmailSender("no-reply@terratrix.io", client)
    with Stubber(client) as stub:
        stub.add_client_error("send_email", service_error_code="MessageRejected")
        with pytest.raises(ClientError):
            await sender.send(Email(to="a@b.example", subject="s", body="b"))


def test_deployed_environment_requires_a_sender(monkeypatch: pytest.MonkeyPatch) -> None:
    staging = Settings(env=Environment.STAGING, jwt_private_key="x")  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="no email sender"):
        default_email_sender(staging)


def test_deployed_environment_uses_ses_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "af-south-1")
    staging = Settings(
        env=Environment.STAGING,
        jwt_private_key="x",  # type: ignore[arg-type]
        email_from="no-reply@terratrix.io",
    )
    sender = default_email_sender(staging)
    assert isinstance(sender, SesEmailSender)
    assert sender.from_address == "no-reply@terratrix.io"
