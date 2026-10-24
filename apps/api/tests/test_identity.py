"""Sign-up, verification, login, refresh rotation, password reset (real Postgres + Redis)."""

from __future__ import annotations

import re
from urllib.parse import unquote

import httpx
import pytest
from httpx import AsyncClient

from app.modules.identity import passwords
from app.modules.identity.email import MemoryEmailSender

PASSWORD = "correct horse battery staple"
SIGNUP = {
    "email": "ada@lapo.example",
    "password": PASSWORD,
    "name": "Ada Obi",
    "organization_name": "LAPO Microfinance",
    "organization_type": "mfb",
}


def _token(outbox: MemoryEmailSender, index: int = -1) -> str:
    match = re.search(r"\?token=(\S+)", outbox.sent[index].body)
    assert match, outbox.sent[index].body
    return unquote(match.group(1))


async def _verified_user(
    api: AsyncClient, outbox: MemoryEmailSender, **overrides: str
) -> dict[str, str]:
    body = {**SIGNUP, **overrides}
    assert (await api.post("/api/v1/auth/signup", json=body)).status_code == 202
    resp = await api.post("/api/v1/auth/verify-email", json={"token": _token(outbox)})
    assert resp.status_code == 204
    return body


async def _login(
    api: AsyncClient, email: str = SIGNUP["email"], password: str = PASSWORD
) -> httpx.Response:
    return await api.post("/api/v1/auth/login", json={"email": email, "password": password})


# --- sign-up and verification ----------------------------------------------------------


async def test_signup_sends_verification_and_blocks_login_until_verified(
    api: AsyncClient, outbox: MemoryEmailSender
) -> None:
    resp = await api.post("/api/v1/auth/signup", json=SIGNUP)
    assert resp.status_code == 202
    assert len(outbox.sent) == 1
    assert outbox.sent[0].to == SIGNUP["email"]
    assert "https://app.test/verify-email?token=" in outbox.sent[0].body

    resp = await _login(api)
    assert resp.status_code == 403
    assert resp.json()["error_code"] == "email_not_verified"

    # Wrong password says nothing about verification.
    resp = await _login(api, password="wrong password here")
    assert resp.status_code == 401
    assert resp.json()["error_code"] == "invalid_credentials"


async def test_verification_link_works_once(api: AsyncClient, outbox: MemoryEmailSender) -> None:
    await api.post("/api/v1/auth/signup", json=SIGNUP)
    token = _token(outbox)
    assert (await api.post("/api/v1/auth/verify-email", json={"token": token})).status_code == 204
    resp = await api.post("/api/v1/auth/verify-email", json={"token": token})
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "invalid_token"


async def test_signup_with_existing_email_does_not_reveal_it(
    api: AsyncClient, outbox: MemoryEmailSender
) -> None:
    await _verified_user(api, outbox)
    resp = await api.post("/api/v1/auth/signup", json={**SIGNUP, "organization_name": "Other MFB"})
    assert resp.status_code == 202  # same answer as a new sign-up
    assert outbox.sent[-1].subject == "You already have a TerraTrix account"
    me = await api.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {(await _login(api)).json()['access_token']}"},
    )
    assert len(me.json()["memberships"]) == 1  # no second organization was created


@pytest.mark.parametrize(
    ("password", "message"),
    [("short pw", "at least 10"), ("ada@lapo.example", "email address")],
)
async def test_weak_passwords_rejected(api: AsyncClient, password: str, message: str) -> None:
    resp = await api.post("/api/v1/auth/signup", json={**SIGNUP, "password": password})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error_code"] == "weak_password"
    assert message in body["detail"]


# --- login, me, refresh, logout --------------------------------------------------------


async def test_login_and_me(api: AsyncClient, outbox: MemoryEmailSender) -> None:
    await _verified_user(api, outbox)
    resp = await _login(api)
    assert resp.status_code == 200
    session = resp.json()
    assert session["token_type"] == "Bearer"
    assert session["expires_in"] == 900
    assert session["organization"]["role"] == "owner"
    assert session["organization"]["organization_name"] == "LAPO Microfinance"

    me = await api.get("/api/v1/me", headers={"Authorization": f"Bearer {session['access_token']}"})
    assert me.status_code == 200
    assert me.json()["user"]["email"] == SIGNUP["email"]
    assert me.json()["organization"]["organization_id"].startswith("org_")


@pytest.mark.parametrize("header", [None, "Bearer not-a-jwt", "Basic abc"])
async def test_me_requires_a_valid_token(api: AsyncClient, header: str | None) -> None:
    headers = {"Authorization": header} if header else {}
    resp = await api.get("/api/v1/me", headers=headers)
    assert resp.status_code == 401
    assert resp.json()["error_code"] == "unauthenticated"


async def test_refresh_rotates_and_detects_reuse(
    api: AsyncClient, outbox: MemoryEmailSender
) -> None:
    await _verified_user(api, outbox)
    first = (await _login(api)).json()

    rotated = await api.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert rotated.status_code == 200
    second = rotated.json()
    assert second["refresh_token"] != first["refresh_token"]

    # The old token comes back (e.g. stolen): rejected, and the whole family is revoked.
    reuse = await api.post("/api/v1/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert reuse.status_code == 401
    after = await api.post("/api/v1/auth/refresh", json={"refresh_token": second["refresh_token"]})
    assert after.status_code == 401


async def test_logout_ends_the_session(api: AsyncClient, outbox: MemoryEmailSender) -> None:
    await _verified_user(api, outbox)
    session = (await _login(api)).json()
    assert (
        await api.post("/api/v1/auth/logout", json={"refresh_token": session["refresh_token"]})
    ).status_code == 204
    resp = await api.post("/api/v1/auth/refresh", json={"refresh_token": session["refresh_token"]})
    assert resp.status_code == 401


async def test_login_is_rate_limited(api: AsyncClient, outbox: MemoryEmailSender) -> None:
    await _verified_user(api, outbox)
    for _ in range(10):
        assert (await _login(api, password="wrong password here")).status_code == 401
    resp = await _login(api)  # even the right password, once over the limit
    assert resp.status_code == 429
    assert int(resp.headers["Retry-After"]) > 0


# --- password reset ----------------------------------------------------------------------


async def test_password_reset(api: AsyncClient, outbox: MemoryEmailSender) -> None:
    await _verified_user(api, outbox)
    old_session = (await _login(api)).json()

    resp = await api.post("/api/v1/auth/password-reset/request", json={"email": SIGNUP["email"]})
    assert resp.status_code == 202
    token = _token(outbox)
    assert "https://app.test/reset-password?token=" in outbox.sent[-1].body

    # A rejected password does not use up the link.
    weak = await api.post(
        "/api/v1/auth/password-reset/confirm", json={"token": token, "password": "too short"}
    )
    assert weak.status_code == 422
    new_password = "a different long passphrase"
    ok = await api.post(
        "/api/v1/auth/password-reset/confirm", json={"token": token, "password": new_password}
    )
    assert ok.status_code == 204

    assert (await _login(api)).status_code == 401
    assert (await _login(api, password=new_password)).status_code == 200
    # Existing sessions end when the password changes.
    stale = await api.post(
        "/api/v1/auth/refresh", json={"refresh_token": old_session["refresh_token"]}
    )
    assert stale.status_code == 401
    # The link works once.
    again = await api.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "password": "yet another passphrase"},
    )
    assert again.status_code == 400


async def test_reset_for_unknown_email_looks_the_same(
    api: AsyncClient, outbox: MemoryEmailSender
) -> None:
    resp = await api.post(
        "/api/v1/auth/password-reset/request", json={"email": "nobody@example.com"}
    )
    assert resp.status_code == 202
    assert outbox.sent == []


# --- breach check (no network) -----------------------------------------------------------


async def test_breach_check_matches_suffix_and_fails_open() -> None:
    # SHA-1("password") = 5BAA6 1E4C9B93F3F0682250B6CF8331B7EE68FD8
    requested: list[str] = []

    def hibp(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.path.rsplit("/", 1)[-1])
        # Padded responses include zero-count decoys, which must not match.
        return httpx.Response(
            200,
            text="0018A45C4D1DEF81644B54AB7F969B88D65:0\n1E4C9B93F3F0682250B6CF8331B7EE68FD8:3861493\n",
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(hibp)) as client:
        assert await passwords.is_breached("password", client)
        assert not await passwords.is_breached("not in the list at all", client)
    assert requested[0] == "5BAA6"  # only the 5-character prefix leaves the server

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    async with httpx.AsyncClient(transport=httpx.MockTransport(down)) as client:
        assert not await passwords.is_breached("password", client)
