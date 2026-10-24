"""Sign-up, email verification, login, refresh rotation and password reset (ARCHITECTURE §12).

Enumeration resistance: sign-up and password-reset requests answer the same way
whether or not an account exists; the email itself tells the owner what happened.
Login checks the password before saying the email is unverified.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

import httpx
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.db import scoped_transaction
from app.core.errors import ErrorCode, ProblemError
from app.core.ids import IdPrefix, new_id
from app.modules.identity import passwords
from app.modules.identity.email import (
    Email,
    EmailSender,
    already_registered_email,
    password_reset_email,
    verification_email,
)
from app.modules.identity.ratelimit import AttemptLimiter
from app.modules.identity.schemas import (
    LoginIn,
    MembershipOut,
    MeOut,
    PasswordResetConfirmIn,
    SessionOut,
    SignupIn,
    UserOut,
)
from app.modules.identity.tokens import (
    AccessClaims,
    JwtKeys,
    hash_token,
    issue_access_token,
    new_opaque_token,
)

log = structlog.get_logger(__name__)

VERIFY = "verify_email"
RESET = "reset_password"


def _invalid_credentials() -> ProblemError:
    return ProblemError(ErrorCode.INVALID_CREDENTIALS, "Email or password is incorrect.")


def _invalid_session() -> ProblemError:
    return ProblemError(ErrorCode.UNAUTHENTICATED, "The session has expired. Sign in again.")


@dataclass
class IdentityService:
    sessions: async_sessionmaker[AsyncSession]
    settings: Settings
    keys: JwtKeys
    email: EmailSender
    http: httpx.AsyncClient
    limiter: AttemptLimiter

    # --- helpers --------------------------------------------------------------------

    def _link(self, path: str, token: str) -> str:
        return f"{self.settings.app_base_url.rstrip('/')}{path}?token={quote(token)}"

    async def _check_password(self, password: str, email: str) -> None:
        problem = passwords.policy_problem(password, email)
        breached = (
            problem is None
            and self.settings.breached_password_check
            and await passwords.is_breached(password, self.http)
        )
        if breached:
            problem = "This password has appeared in a data breach. Choose a different one."
        if problem:
            raise ProblemError(
                ErrorCode.WEAK_PASSWORD, problem, errors=[{"field": "password", "message": problem}]
            )

    async def _new_email_token(
        self, session: AsyncSession, user_id: str, purpose: str, ttl: timedelta
    ) -> str:
        token, digest = new_opaque_token()
        # One live token per purpose: issuing a new one retires the old ones.
        await session.execute(
            text(
                "UPDATE tenant.email_tokens SET used_at = now() "
                "WHERE user_id = :u AND purpose = :p AND used_at IS NULL"
            ),
            {"u": user_id, "p": purpose},
        )
        await session.execute(
            text(
                "INSERT INTO tenant.email_tokens (token_hash, user_id, purpose, expires_at) "
                "VALUES (:h, :u, :p, now() + :ttl)"
            ),
            {"h": digest, "u": user_id, "p": purpose, "ttl": ttl},
        )
        return token

    async def _consume_email_token(self, session: AsyncSession, token: str, purpose: str) -> str:
        row = (
            await session.execute(
                text(
                    "UPDATE tenant.email_tokens SET used_at = now() "
                    "WHERE token_hash = :h AND purpose = :p AND used_at IS NULL AND expires_at > now() "
                    "RETURNING user_id"
                ),
                {"h": hash_token(token), "p": purpose},
            )
        ).first()
        if row is None:
            raise ProblemError(
                ErrorCode.INVALID_TOKEN, "This link is invalid or has expired. Request a new one."
            )
        return str(row.user_id)

    async def _memberships(self, user_id: str) -> list[MembershipOut]:
        async with scoped_transaction(self.sessions, user_id=user_id) as session:
            rows = await session.execute(
                text(
                    "SELECT m.org_id, o.name, m.role FROM tenant.memberships m "
                    "JOIN tenant.organizations o ON o.id = m.org_id "
                    "WHERE m.user_id = :u ORDER BY m.created_at, m.org_id"
                ),
                {"u": user_id},
            )
            return [
                MembershipOut(organization_id=r.org_id, organization_name=r.name, role=r.role)
                for r in rows
            ]

    async def _issue_session(
        self, user: UserOut, membership: MembershipOut, *, family_id: str | None = None
    ) -> SessionOut:
        refresh, digest = new_opaque_token()
        ttl = timedelta(days=self.settings.refresh_token_ttl_days)
        async with self.sessions() as session, session.begin():
            await session.execute(
                text(
                    "INSERT INTO tenant.refresh_tokens "
                    "(id, family_id, user_id, org_id, token_hash, expires_at) "
                    "VALUES (:id, :f, :u, :o, :h, now() + :ttl)"
                ),
                {
                    "id": new_id(IdPrefix.REFRESH_TOKEN),
                    "f": family_id or new_id(IdPrefix.REFRESH_TOKEN),
                    "u": user.id,
                    "o": membership.organization_id,
                    "h": digest,
                    "ttl": ttl,
                },
            )
        access = issue_access_token(
            self.keys,
            self.settings,
            AccessClaims(user_id=user.id, org_id=membership.organization_id, role=membership.role),
        )
        return SessionOut(
            access_token=access,
            expires_in=self.settings.access_token_ttl_seconds,
            refresh_token=refresh,
            refresh_expires_in=int(ttl.total_seconds()),
            user=user,
            organization=membership,
        )

    # --- flows ----------------------------------------------------------------------

    async def signup(self, body: SignupIn) -> None:
        await self._check_password(body.password, body.email)
        async with self.sessions() as session, session.begin():
            existing = (
                await session.execute(
                    text("SELECT id, name, email_verified_at FROM tenant.users WHERE email = :e"),
                    {"e": body.email},
                )
            ).first()
            if existing is not None:
                if existing.email_verified_at is None:
                    token = await self._new_email_token(
                        session, existing.id, VERIFY, self._verify_ttl
                    )
                    message = verification_email(
                        body.email,
                        existing.name,
                        self._link("/verify-email", token),
                        self._verify_hours,
                    )
                else:
                    token = await self._new_email_token(
                        session, existing.id, RESET, self._reset_ttl
                    )
                    message = already_registered_email(
                        body.email, self._link("/reset-password", token)
                    )
                log.info("auth.signup_existing_email")
            else:
                message = await self._create_account(session, body)
        await self.email.send(message)

    async def _create_account(self, session: AsyncSession, body: SignupIn) -> Email:
        user_id, org_id = new_id(IdPrefix.USER), new_id(IdPrefix.ORGANIZATION)
        # RLS on organizations and memberships: act as the new organization.
        await session.execute(
            text("SELECT set_config('app.org_id', :o, true), set_config('app.user_id', :u, true)"),
            {"o": org_id, "u": user_id},
        )
        await session.execute(
            text(
                "INSERT INTO tenant.users (id, email, name, password_hash) VALUES (:id, :e, :n, :h)"
            ),
            {
                "id": user_id,
                "e": body.email,
                "n": body.name,
                "h": passwords.hash_password(body.password),
            },
        )
        await session.execute(
            text("INSERT INTO tenant.organizations (id, name, type) VALUES (:id, :n, :t)"),
            {"id": org_id, "n": body.organization_name, "t": body.organization_type},
        )
        await session.execute(
            text("INSERT INTO tenant.memberships (org_id, user_id, role) VALUES (:o, :u, 'owner')"),
            {"o": org_id, "u": user_id},
        )
        token = await self._new_email_token(session, user_id, VERIFY, self._verify_ttl)
        log.info("auth.signup", user_id=user_id, org_id=org_id)
        return verification_email(
            body.email, body.name, self._link("/verify-email", token), self._verify_hours
        )

    async def verify_email(self, token: str) -> None:
        async with self.sessions() as session, session.begin():
            user_id = await self._consume_email_token(session, token, VERIFY)
            await session.execute(
                text(
                    "UPDATE tenant.users SET email_verified_at = coalesce(email_verified_at, now()) "
                    "WHERE id = :u"
                ),
                {"u": user_id},
            )
        log.info("auth.email_verified", user_id=user_id)

    async def login(self, body: LoginIn, client_ip: str) -> SessionOut:
        for scope, subject, limit in (
            ("login_email", body.email, self.settings.login_attempts_per_email),
            ("login_ip", client_ip, self.settings.login_attempts_per_ip),
        ):
            wait = await self.limiter.hit(
                scope, subject, limit=limit, window_seconds=self.settings.login_window_seconds
            )
            if wait is not None:
                raise ProblemError(
                    ErrorCode.RATE_LIMITED,
                    "Too many sign-in attempts. Try again later.",
                    headers={"Retry-After": str(wait)},
                )

        async with self.sessions() as session, session.begin():
            row = (
                await session.execute(
                    text(
                        "SELECT id, email, name, password_hash, email_verified_at "
                        "FROM tenant.users WHERE email = :e"
                    ),
                    {"e": body.email},
                )
            ).first()
            if not passwords.verify_password(row.password_hash if row else None, body.password):
                log.info("auth.login_failed")
                raise _invalid_credentials()
            assert row is not None
            if passwords.needs_rehash(row.password_hash):
                await session.execute(
                    text("UPDATE tenant.users SET password_hash = :h WHERE id = :u"),
                    {"h": passwords.hash_password(body.password), "u": row.id},
                )
        if row.email_verified_at is None:
            raise ProblemError(
                ErrorCode.EMAIL_NOT_VERIFIED,
                "Confirm your email address first. We have sent you a link.",
            )

        memberships = await self._memberships(row.id)
        chosen = next(
            (m for m in memberships if m.organization_id == body.organization_id),
            memberships[0] if memberships and body.organization_id is None else None,
        )
        if chosen is None:
            raise _invalid_credentials()
        await self.limiter.reset("login_email", body.email)
        log.info("auth.login", user_id=row.id, org_id=chosen.organization_id)
        return await self._issue_session(UserOut(id=row.id, email=row.email, name=row.name), chosen)

    async def refresh(self, refresh_token: str) -> SessionOut:
        async with self.sessions() as session, session.begin():
            row = (
                await session.execute(
                    text(
                        "SELECT id, family_id, user_id, org_id, expires_at, used_at, revoked_at "
                        "FROM tenant.refresh_tokens WHERE token_hash = :h FOR UPDATE"
                    ),
                    {"h": hash_token(refresh_token)},
                )
            ).first()
            if row is None or row.revoked_at is not None or row.expires_at <= datetime.now(UTC):
                raise _invalid_session()
            reused = row.used_at is not None
            if not reused:
                await session.execute(
                    text("UPDATE tenant.refresh_tokens SET used_at = now() WHERE id = :id"),
                    {"id": row.id},
                )
            user = (
                await session.execute(
                    text("SELECT id, email, name FROM tenant.users WHERE id = :u"),
                    {"u": row.user_id},
                )
            ).one()
        if reused:
            # A rotated token came back: assume it was stolen and end the whole session.
            # Revoked in its own committed transaction: raising inside the one above
            # would roll the revocation back.
            async with self.sessions() as session, session.begin():
                await self._revoke_family(session, row.family_id)
            log.warning("auth.refresh_reuse_detected", user_id=row.user_id, family=row.family_id)
            raise _invalid_session()

        membership = next(
            (m for m in await self._memberships(user.id) if m.organization_id == row.org_id), None
        )
        if membership is None:  # removed from the organization since login
            async with self.sessions() as session, session.begin():
                await self._revoke_family(session, row.family_id)
            raise _invalid_session()
        return await self._issue_session(
            UserOut(id=user.id, email=user.email, name=user.name),
            membership,
            family_id=row.family_id,
        )

    async def logout(self, refresh_token: str) -> None:
        async with self.sessions() as session, session.begin():
            row = (
                await session.execute(
                    text("SELECT family_id FROM tenant.refresh_tokens WHERE token_hash = :h"),
                    {"h": hash_token(refresh_token)},
                )
            ).first()
            if row is not None:
                await self._revoke_family(session, row.family_id)

    async def _revoke_family(self, session: AsyncSession, family_id: str) -> None:
        await session.execute(
            text(
                "UPDATE tenant.refresh_tokens SET revoked_at = now() "
                "WHERE family_id = :f AND revoked_at IS NULL"
            ),
            {"f": family_id},
        )

    async def request_password_reset(self, email: str) -> None:
        wait = await self.limiter.hit("reset_email", email, limit=5, window_seconds=3600)
        if wait is not None:
            return  # silently: the answer must not reveal anything
        async with self.sessions() as session, session.begin():
            row = (
                await session.execute(
                    text("SELECT id FROM tenant.users WHERE email = :e"), {"e": email}
                )
            ).first()
            if row is None:
                log.info("auth.reset_unknown_email")
                return
            token = await self._new_email_token(session, row.id, RESET, self._reset_ttl)
        await self.email.send(
            password_reset_email(
                email,
                self._link("/reset-password", token),
                self.settings.password_reset_ttl_minutes,
            )
        )

    async def reset_password(self, body: PasswordResetConfirmIn) -> None:
        # Check the new password before using up the link, so a rejected password
        # does not force the user to request another email.
        async with self.sessions() as session, session.begin():
            email = (
                await session.execute(
                    text(
                        "SELECT u.email FROM tenant.email_tokens t JOIN tenant.users u ON u.id = t.user_id "
                        "WHERE t.token_hash = :h AND t.purpose = :p AND t.used_at IS NULL "
                        "AND t.expires_at > now()"
                    ),
                    {"h": hash_token(body.token), "p": RESET},
                )
            ).scalar_one_or_none()
        if email is None:
            raise ProblemError(
                ErrorCode.INVALID_TOKEN, "This link is invalid or has expired. Request a new one."
            )
        await self._check_password(body.password, email)
        async with self.sessions() as session, session.begin():
            user_id = await self._consume_email_token(session, body.token, RESET)
            # The reset link proves control of the inbox, so it also verifies the email.
            await session.execute(
                text(
                    "UPDATE tenant.users SET password_hash = :h, password_changed_at = now(), "
                    "email_verified_at = coalesce(email_verified_at, now()) WHERE id = :u"
                ),
                {"h": passwords.hash_password(body.password), "u": user_id},
            )
            await session.execute(
                text(
                    "UPDATE tenant.refresh_tokens SET revoked_at = now() "
                    "WHERE user_id = :u AND revoked_at IS NULL"
                ),
                {"u": user_id},
            )
        log.info("auth.password_reset", user_id=user_id)

    async def me(self, claims: AccessClaims) -> MeOut:
        async with self.sessions() as session, session.begin():
            user = (
                await session.execute(
                    text("SELECT id, email, name FROM tenant.users WHERE id = :u"),
                    {"u": claims.user_id},
                )
            ).first()
        memberships = await self._memberships(claims.user_id)
        current = next((m for m in memberships if m.organization_id == claims.org_id), None)
        if user is None or current is None:
            raise _invalid_session()
        return MeOut(
            user=UserOut(id=user.id, email=user.email, name=user.name),
            organization=current,
            memberships=memberships,
        )

    @property
    def _verify_hours(self) -> int:
        return self.settings.email_verification_ttl_hours

    @property
    def _verify_ttl(self) -> timedelta:
        return timedelta(hours=self.settings.email_verification_ttl_hours)

    @property
    def _reset_ttl(self) -> timedelta:
        return timedelta(minutes=self.settings.password_reset_ttl_minutes)
