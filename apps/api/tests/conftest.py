from __future__ import annotations

import asyncio
import json
import os
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from urllib.parse import unquote

import pytest
from alembic import command
from alembic.config import Config
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from pydantic import PostgresDsn, RedisDsn
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Environment, Settings
from app.main import create_app
from app.modules.identity.email import MemoryEmailSender

API_DIR = Path(__file__).resolve().parents[1]
# Local docker compose publishes Postgres on 5433; CI overrides with TT_TEST_PG.
PG = os.environ.get("TT_TEST_PG", "localhost:5433")
TEST_DB = f"{PG}/terratrix_test"
APP_URL = f"postgresql+asyncpg://tt_app:tt_app@{TEST_DB}"
MIGRATOR_URL = f"postgresql+asyncpg://terratrix:terratrix@{TEST_DB}"
REDIS_URL = os.environ.get("TT_TEST_REDIS", "redis://localhost:6379/15")
TENANT_TABLES = (
    "tenant.api_keys, tenant.email_tokens, tenant.refresh_tokens, tenant.memberships, "
    "tenant.users, tenant.organizations"
)


@pytest.fixture
def settings() -> Settings:
    return Settings(env=Environment.TEST, log_json=True)


@pytest.fixture
async def client(settings: Settings) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


# --- database-backed tests ------------------------------------------------------------


async def _reachable() -> bool:
    engine = create_async_engine(MIGRATOR_URL)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except OSError:
        return False
    except Exception:
        return False
    finally:
        await engine.dispose()


@pytest.fixture(scope="session")
def migrated_db() -> None:
    if not asyncio.run(_reachable()):
        if os.environ.get("CI"):
            pytest.fail(f"test database {TEST_DB} is not reachable")
        pytest.skip(f"test database {TEST_DB} is not reachable (run docker compose up)")
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", MIGRATOR_URL)
    command.upgrade(cfg, "head")


@pytest.fixture
def db_settings(migrated_db: None) -> Settings:
    return Settings(
        env=Environment.TEST,
        log_json=True,
        database_url=PostgresDsn(APP_URL),
        migrator_database_url=PostgresDsn(MIGRATOR_URL),
        redis_url=RedisDsn(REDIS_URL),
        breached_password_check=False,
        app_base_url="https://app.test",
    )


@pytest.fixture
async def clean_db(db_settings: Settings) -> None:
    engine = create_async_engine(MIGRATOR_URL)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {TENANT_TABLES} CASCADE"))
    await engine.dispose()
    redis = Redis.from_url(REDIS_URL)
    await redis.flushdb()
    await redis.aclose()


@pytest.fixture
def app_db_url(migrated_db: None) -> str:
    """Connection URL for the app role (tt_app), to check RLS directly."""
    return APP_URL


@pytest.fixture
def outbox() -> MemoryEmailSender:
    return MemoryEmailSender()


@pytest.fixture
async def api(
    db_settings: Settings, clean_db: None, outbox: MemoryEmailSender
) -> AsyncIterator[AsyncClient]:
    app = create_app(db_settings, email_sender=outbox)
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


async def _signed_in_owner(api: AsyncClient, outbox: MemoryEmailSender) -> dict[str, str]:
    """A verified, signed-in organization owner: access token, org and user ids."""
    password = "a long enough passphrase"
    body = {
        "email": "owner@first.example",
        "password": password,
        "name": "Owner One",
        "organization_name": "First MFB",
        "organization_type": "mfb",
    }
    assert (await api.post("/api/v1/auth/signup", json=body)).status_code == 202
    token = unquote(re.search(r"\?token=(\S+)", outbox.sent[-1].body).group(1))  # type: ignore[union-attr]
    assert (await api.post("/api/v1/auth/verify-email", json={"token": token})).status_code == 204
    session = (
        await api.post("/api/v1/auth/login", json={"email": body["email"], "password": password})
    ).json()
    return {
        "access_token": session["access_token"],
        "org_id": session["organization"]["organization_id"],
        "user_id": session["user"]["id"],
    }


@pytest.fixture
async def owner(api: AsyncClient, outbox: MemoryEmailSender) -> dict[str, str]:
    """A verified, signed-in organization owner: access token, org and user ids."""
    return await _signed_in_owner(api, outbox)


MigratorSql = Callable[..., Awaitable[None]]


@pytest.fixture
def migrator_sql(migrated_db: None) -> MigratorSql:
    """Run SQL as the schema owner, for test setup the API has no endpoint for yet."""

    async def run(sql: str, **params: object) -> None:
        engine = create_async_engine(MIGRATOR_URL)
        async with engine.begin() as conn:
            await conn.execute(text(sql), params)
        await engine.dispose()

    return run


# --- a small published data version for report tests ---------------------------------

TEST_DV = "test-api-v4"
KANO = (12.0, 8.52)  # inside the test country
NORTH_EDGE = (13.95, 8.0)  # border cell outside the test country (edge at 13.9N)
SPLIT = (9.0, 7.5)  # LGA-split cell; its centre lies in "Split East"
FLOOD_ONLY = (10.0, 8.0)  # has a flood score but no heat score
LOW_AGREEMENT = (
    11.0,
    6.0,
)  # all three hazards, but CHIRPS and ERA5 disagree; outside the test stack
DROUGHT_PCT = {
    "DRT_FREQ": 80.0,
    "DRY_SPELLS": 75.0,
    "CDD_MAX": 70.0,
    "ONSET_SD": 40.0,
    "RAIN_SEASON": 65.0,
    "RAIN_TREND": 62.0,
    "RX5DAY": 30.0,
}
DROUGHT_VALUES = {
    "DRT_FREQ": 0.4,
    "DRY_SPELLS": 1.6,
    "CDD_MAX": 18.0,
    "ONSET_SD": 14.0,
    "RAIN_SEASON": 520.0,
    "RAIN_TREND": -2.1,
    "RX5DAY": 95.0,
}


# A low-lying cell close to a river. INUND_FREQ is missing, as before Sentinel-1.
FLOOD_INDICATORS = {
    "values": {
        "INUND_FREQ": None,
        "HAND": 2.5,
        "DIST_RIVER": 800.0,
        "GSW_OCC_500M": 35.0,
        "RX5DAY": 95.0,
    },
    "percentiles": {"HAND": 92.0, "DIST_RIVER": 90.0, "GSW_OCC_500M": 70.0, "RX5DAY": 30.0},
    "missing": ["INUND_FREQ"],
}


HEAT_INDICATORS = {
    "values": {"HEAT_DAYS": 7.5, "HEAT_FREQ": 0.6, "HEAT_TREND": 0.25},
    "percentiles": {"HEAT_DAYS": 88.0, "HEAT_FREQ": 80.0, "HEAT_TREND": 70.0},
    "trend_p": {"HEAT_TREND": 0.03},
    "era5_px": 1,
}


def _heat_score() -> int:
    from terratrix_scoring import Hazard, load_config, subscore
    from terratrix_scoring.subscore import IndicatorInput

    cfg = load_config("1.0")
    inputs = {
        code: IndicatorInput(percentile=p, trend_p_value=0.03 if code == "HEAT_TREND" else None)
        for code, p in HEAT_INDICATORS["percentiles"].items()
    }
    return subscore(Hazard.HEAT, inputs, cfg).score


def _flood_score() -> int:
    from terratrix_scoring import Hazard, load_config, subscore
    from terratrix_scoring.subscore import IndicatorInput

    cfg = load_config("1.0")
    inputs = {
        code: IndicatorInput(percentile=p) for code, p in FLOOD_INDICATORS["percentiles"].items()
    }
    return subscore(Hazard.FLOOD, inputs, cfg).score


def _drought_score() -> int:
    from terratrix_scoring import Hazard, load_config, subscore
    from terratrix_scoring.subscore import IndicatorInput

    cfg = load_config("1.0")
    inputs = {
        code: IndicatorInput(
            percentile=DROUGHT_PCT[code], trend_p_value=0.04 if code == "RAIN_TREND" else None
        )
        for code in cfg.subscores[Hazard.DROUGHT]
    }
    return subscore(Hazard.DROUGHT, inputs, cfg).score


async def _seed_reference() -> None:
    import h3
    import shapely

    engine = create_async_engine(MIGRATOR_URL)
    async with engine.begin() as conn:
        exists = (
            await conn.execute(
                text("SELECT 1 FROM ref.data_versions WHERE version = :v"), {"v": TEST_DV}
            )
        ).first()
        if exists is None:
            await conn.execute(
                text(
                    "INSERT INTO ref.model_versions (version, config, calendars) VALUES ('1.0', '{}', '{}') "
                    "ON CONFLICT DO NOTHING"
                )
            )
            await conn.execute(
                text(
                    "INSERT INTO ref.data_versions (version, model_version, lineage) VALUES (:v, '1.0', '{}')"
                ),
                {"v": TEST_DV},
            )
            cells = [
                (KANO, "Kano", "Kano Municipal", "SUDAN_SAVANNA", False, False),
                (NORTH_EDGE, "Sokoto", "Illela", "SUDAN_SAVANNA", True, False),
                (SPLIT, "Kaduna", "Split West", "NORTHERN_GUINEA_SAVANNA", False, True),
                (FLOOD_ONLY, "Kaduna", "Mid", "NORTHERN_GUINEA_SAVANNA", False, False),
                (LOW_AGREEMENT, "Niger", "Mokwa", "NORTHERN_GUINEA_SAVANNA", False, False),
            ]
            for (lat, lng), state, lga, aez, border, split in cells:
                cell = h3.latlng_to_cell(lat, lng, 7)
                ring = [(x, y) for y, x in h3.cell_to_boundary(cell)]
                await conn.execute(
                    text(
                        "INSERT INTO ref.grid_cells (cell_id, centroid, boundary, state, lga, aez, chirps_px, "
                        "era5_px, is_border, is_lga_split) VALUES (:c, ST_SetSRID(ST_MakePoint(:lng, :lat), "
                        "4326)::geography, ST_GeogFromText(:wkt), :s, :l, :a, 0, 0, :b, :sp) "
                        "ON CONFLICT (cell_id) DO NOTHING"
                    ),
                    {
                        "c": cell,
                        "lat": lat,
                        "lng": lng,
                        "wkt": "SRID=4326;" + shapely.Polygon(ring).wkt,
                        "s": state,
                        "l": lga,
                        "a": aez,
                        "b": border,
                        "sp": split,
                    },
                )
            await conn.execute(
                text(
                    "CREATE TABLE ref.cell_scores_test_api_v4 (LIKE ref.cell_scores INCLUDING DEFAULTS INCLUDING CONSTRAINTS)"
                )
            )
            await conn.execute(
                text(
                    "ALTER TABLE ref.cell_scores ATTACH PARTITION ref.cell_scores_test_api_v4 FOR VALUES IN ('test-api-v4')"
                )
            )
            indicators = json.dumps(
                {
                    "values": DROUGHT_VALUES,
                    "percentiles": DROUGHT_PCT,
                    "trend_p": {"RAIN_TREND": 0.04},
                }
            )
            flood_indicators = json.dumps({**json.loads(indicators), "flood": FLOOD_INDICATORS})
            full_indicators = json.dumps(
                {**json.loads(indicators), "flood": FLOOD_INDICATORS, "heat": HEAT_INDICATORS}
            )
            agreement = {KANO: 0.8, LOW_AGREEMENT: 0.0}  # CHIRPS vs ERA5 correlation per cell
            for lat, lng in (KANO, NORTH_EDGE, SPLIT, FLOOD_ONLY, LOW_AGREEMENT):
                with_flood = (lat, lng) in (KANO, FLOOD_ONLY, LOW_AGREEMENT)
                with_heat = (lat, lng) in (
                    KANO,
                    LOW_AGREEMENT,
                )  # SPLIT and the border cell have neither
                await conn.execute(
                    text(
                        "INSERT INTO ref.cell_scores (data_version, cell_id, crop_type, planting_bucket, "
                        "hist_window, model_version, drought_score, heat_score, flood_cell_score, "
                        "indicators, confidence_parts) VALUES "
                        "(:v, :c, 'maize', :b, 30, '1.0', :score, :heat, :flood, "
                        "CAST(:ind AS jsonb), CAST(:parts AS jsonb))"
                    ),
                    {
                        "v": TEST_DV,
                        "c": h3.latlng_to_cell(lat, lng, 7),
                        "score": _drought_score(),
                        "parts": json.dumps(
                            {"source_agreement": agreement[(lat, lng)]}
                            if (lat, lng) in agreement
                            else {}
                        ),
                        "heat": _heat_score() if with_heat else None,
                        "flood": _flood_score() if with_flood else None,
                        "ind": full_indicators
                        if with_heat
                        else flood_indicators
                        if with_flood
                        else indicators,
                        "b": "MAIN",
                    },
                )
            # National quantile tables (101 points) for the point-level flood indicators.
            tables = {
                "HAND": [float(i) for i in range(101)],  # metres
                "DIST_RIVER": [100.0 * i for i in range(101)],  # metres
                "GSW_OCC_500M": [float(i) for i in range(101)],  # percent
                "RX5DAY": [2.0 * i for i in range(101)],  # mm
            }
            for indicator, q in tables.items():
                await conn.execute(
                    text(
                        "INSERT INTO ref.percentile_tables (data_version, indicator, crop_type, "
                        "planting_bucket, hist_window, quantiles) VALUES "
                        "(:v, :i, 'maize', 'MAIN', 30, CAST(:q AS float8[]))"
                    ),
                    {"v": TEST_DV, "i": indicator, "q": q},
                )
        # Boundaries are not versioned; other test modules replace them too.
        await conn.execute(text("DELETE FROM ref.admin_boundaries"))
        for level, name, state, geom in [
            # Densified: on a geography, a long straight edge is a great-circle arc that bulges.
            (
                "country",
                "Nigeria",
                None,
                shapely.segmentize(shapely.box(2.7, 4.3, 14.7, 13.9), 0.05),
            ),
            ("lga", "Split East", "Kaduna", shapely.box(7.4, 8.9, 7.7, 9.1)),
        ]:
            await conn.execute(
                text(
                    "INSERT INTO ref.admin_boundaries (level, name, state, geom, source) VALUES "
                    "(:lv, :n, :s, ST_Multi(ST_GeomFromText(:wkt, 4326))::geography, 'test')"
                ),
                {"lv": level, "n": name, "s": state, "wkt": geom.wkt},
            )
        await conn.execute(
            text(
                "INSERT INTO ref.system_config (id, active_model_version, active_data_version) "
                "VALUES (true, '1.0', :v) ON CONFLICT (id) DO UPDATE SET active_data_version = :v"
            ),
            {"v": TEST_DV},
        )
    await engine.dispose()


@pytest.fixture
async def published(migrated_db: None) -> str:
    """A tiny active data version: Kano, a border cell outside Nigeria, an LGA-split cell."""
    await _seed_reference()
    return TEST_DV


# --- a synthetic flood stack around Kano (the point-level flood path) ---------------------

PX = 1 / 3600
STACK_HAND_M, STACK_DIST_M, STACK_GSW = 3.0, 1200.0, 20.0


@pytest.fixture
def flood_stack(tmp_path: Path) -> Path:
    """Six uint16 bands over 11.9 to 12.1 N, 8.4 to 8.6 E with constant, known values."""
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    from terratrix_scoring.flood import ELEV_OFFSET, NODATA

    size = round(0.2 / PX)
    data = np.full((6, size, size), NODATA, dtype=np.uint16)
    data[0] = ELEV_OFFSET + 480
    data[1] = round(STACK_HAND_M * 10)
    data[2] = round(STACK_DIST_M / 10)
    data[3] = round(STACK_GSW)
    data[5] = 0
    path = tmp_path / "flood_stack.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=size,
        height=size,
        count=6,
        dtype="uint16",
        crs="EPSG:4326",
        transform=from_origin(8.4, 12.1, PX, PX),
        nodata=NODATA,
        tiled=True,
        blockxsize=256,
        blockysize=256,
    ) as dst:
        dst.write(data)
    return path


@pytest.fixture
async def api_stack(
    db_settings: Settings, clean_db: None, outbox: MemoryEmailSender, flood_stack: Path
) -> AsyncIterator[AsyncClient]:
    """The API with the synthetic flood stack configured."""
    settings = db_settings.model_copy(update={"flood_stack_path": str(flood_stack)})
    app = create_app(settings, email_sender=outbox)
    async with LifespanManager(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


@pytest.fixture
async def owner_stack(api_stack: AsyncClient, outbox: MemoryEmailSender) -> dict[str, str]:
    return await _signed_in_owner(api_stack, outbox)
