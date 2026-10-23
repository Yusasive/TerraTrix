from fastapi import APIRouter, FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.errors import ErrorCode, ProblemError
from app.main import create_app

PROBLEM = "application/problem+json"


class Point(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


def _app_with_probe_routes(settings: Settings) -> FastAPI:
    app = create_app(settings)
    probe = APIRouter()

    @probe.post("/probe/validate")
    async def validate(point: Point) -> dict[str, str]:
        return {"ok": "yes"}

    @probe.get("/probe/coverage")
    async def out_of_coverage() -> None:
        raise ProblemError(
            ErrorCode.LOCATION_OUT_OF_COVERAGE,
            "The coordinate is outside the current coverage area (Nigeria).",
        )

    @probe.get("/probe/boom")
    async def boom() -> None:
        raise RuntimeError("secret internals")

    app.include_router(probe)
    return app


async def _client(settings: Settings) -> AsyncClient:
    transport = ASGITransport(app=_app_with_probe_routes(settings), raise_app_exceptions=False)
    return AsyncClient(transport=transport, base_url="http://test")


async def test_problem_error_shape(settings: Settings) -> None:
    async with await _client(settings) as c:
        resp = await c.get("/probe/coverage")
    assert resp.status_code == 422
    assert resp.headers["content-type"] == PROBLEM
    body = resp.json()
    assert body["type"] == "https://docs.terratrix.io/errors/location-out-of-coverage"
    assert body["error_code"] == "location_out_of_coverage"
    assert body["instance"] == "/probe/coverage"
    assert body["request_id"] == resp.headers["X-Request-ID"]


async def test_validation_errors_do_not_echo_input(settings: Settings) -> None:
    async with await _client(settings) as c:
        resp = await c.post("/probe/validate", json={"latitude": 123.456789, "longitude": 8.6})
    assert resp.status_code == 422
    body = resp.json()
    assert body["error_code"] == "validation_error"
    assert body["errors"][0]["field"] == "latitude"
    assert "123.456789" not in resp.text


async def test_malformed_json_is_400(settings: Settings) -> None:
    async with await _client(settings) as c:
        resp = await c.post(
            "/probe/validate", content=b"{not json", headers={"content-type": "application/json"}
        )
    assert resp.status_code == 400
    assert resp.json()["error_code"] == "malformed_request"


async def test_unknown_route_is_problem_404(settings: Settings) -> None:
    async with await _client(settings) as c:
        resp = await c.get("/api/v1/nope")
    assert resp.status_code == 404
    assert resp.json()["error_code"] == "not_found"


async def test_unhandled_error_hides_internals(settings: Settings) -> None:
    async with await _client(settings) as c:
        resp = await c.get("/probe/boom")
    assert resp.status_code == 500
    assert resp.json()["error_code"] == "internal_error"
    assert "secret internals" not in resp.text
