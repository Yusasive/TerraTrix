from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from redis.asyncio import Redis

from app.core.config import Settings, get_settings
from app.core.db import create_engine, create_sessionmaker
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.sentry import init_sentry
from app.modules.access.limits import QuotaCounter, TokenBucket
from app.modules.access.router import router as access_router
from app.modules.access.service import AccessService
from app.modules.identity.email import ConsoleEmailSender, EmailSender, SmtpEmailSender
from app.modules.identity.ratelimit import AttemptLimiter
from app.modules.identity.router import router as identity_router
from app.modules.identity.service import IdentityService
from app.modules.identity.tokens import JwtKeys, SigningKeyMissingError
from app.modules.privacy.crypto import CoordinateCipher, KeyRingProvider, LocalKeyProvider
from app.modules.reference.router import router as reference_router
from app.modules.reports.flood_stack import FloodStackReader
from app.modules.reports.router import router as reports_router
from app.modules.reports.service import ReportService
from terratrix_scoring import load_calendars, load_config


def default_email_sender(settings: Settings) -> EmailSender:
    if settings.is_deployed:
        if not (settings.email_from and settings.smtp_host):
            raise RuntimeError("no email sender configured for a deployed environment")
        return SmtpEmailSender(
            host=settings.smtp_host,
            port=settings.smtp_port,
            from_address=settings.email_from,
            username=settings.smtp_user,
            password=settings.smtp_password.get_secret_value() if settings.smtp_password else None,
        )
    return ConsoleEmailSender()


def default_cipher(settings: Settings) -> CoordinateCipher:
    if settings.is_deployed:
        # Never protect real coordinates with the static development key.
        if settings.coords_keys is None:
            raise RuntimeError("coordinate encryption needs a key ring in a deployed environment")
        return CoordinateCipher(KeyRingProvider.from_spec(settings.coords_keys.get_secret_value()))
    return CoordinateCipher(
        LocalKeyProvider(bytes.fromhex(settings.coords_master_key.get_secret_value()))
    )


class ConfigurationError(RuntimeError):
    """Settings that stop the API from starting, all listed at once."""


def _startup_parts(
    settings: Settings, email_sender: EmailSender | None
) -> tuple[JwtKeys, CoordinateCipher, EmailSender]:
    """Build the parts that depend on secrets, and report every bad setting in one message.

    Checking them one at a time meant one failed deploy per mistake.
    """
    problems: list[str] = []
    keys = cipher = sender = None
    try:
        keys = JwtKeys.from_settings(settings)
    except (SigningKeyMissingError, ValueError) as exc:
        problems.append(str(exc))
    try:
        cipher = default_cipher(settings)
    except (RuntimeError, ValueError) as exc:
        problems.append(f"TT_COORDS_KEYS: {exc}")
    try:
        sender = email_sender or default_email_sender(settings)
    except RuntimeError as exc:
        problems.append(f"{exc} (set TT_EMAIL_FROM and TT_SMTP_HOST)")
    if problems or keys is None or cipher is None or sender is None:
        listed = "\n".join(f"  - {p}" for p in problems)
        raise ConfigurationError(f"TerraTrix cannot start. Fix these settings:\n{listed}")
    return keys, cipher, sender


def create_app(
    settings: Settings | None = None, *, email_sender: EmailSender | None = None
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json=settings.log_json)
    init_sentry(settings)
    keys, cipher, sender = _startup_parts(settings, email_sender)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings)
        redis = Redis.from_url(str(settings.redis_url))
        http = httpx.AsyncClient(headers={"User-Agent": "TerraTrix/1.0"})
        sessions = create_sessionmaker(engine)
        app.state.engine = engine
        app.state.sessions = sessions
        app.state.identity = IdentityService(
            sessions=sessions,
            settings=settings,
            keys=keys,
            email=sender,
            http=http,
            limiter=AttemptLimiter(redis),
        )
        app.state.reports = ReportService(
            sessions=sessions,
            redis=redis,
            quota=QuotaCounter(redis),
            cipher=cipher,
            cfg=load_config(settings.default_model_version),
            calendars=load_calendars(),
            flood_stack=FloodStackReader(settings.flood_stack_path)
            if settings.flood_stack_path
            else None,
        )
        app.state.access = AccessService(
            sessions=sessions, redis=redis, bucket=TokenBucket(redis), quota=QuotaCounter(redis)
        )
        try:
            yield
        finally:
            await http.aclose()
            await redis.aclose()
            await engine.dispose()

    app = FastAPI(
        title="TerraTrix Risk API",
        version="1.0.0",
        summary="Location-level climate risk for agricultural lending in Nigeria.",
        lifespan=lifespan,
        # Interactive docs only outside production; the public reference lives at docs.terratrix.io.
        docs_url=None if settings.is_deployed else "/docs",
        redoc_url=None,
    )
    app.add_middleware(RequestContextMiddleware)
    install_error_handlers(app)
    app.include_router(reference_router)
    app.include_router(identity_router)
    app.include_router(access_router)
    app.include_router(reports_router)
    return app


app = create_app()
