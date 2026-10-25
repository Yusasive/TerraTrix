from httpx import AsyncClient

from app.core.ids import IdPrefix, has_prefix


async def test_health(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {
        "status": "ok",
        "service": "risk-api",
        "release": "dev",
        "model_version": "1.0",
    }
    assert has_prefix(resp.headers["X-Request-ID"], IdPrefix.REQUEST)


async def test_safe_incoming_request_id_is_echoed(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/health", headers={"X-Request-ID": "lms-trace-12345678"})
    assert resp.headers["X-Request-ID"] == "lms-trace-12345678"

    unsafe = await client.get("/api/v1/health", headers={"X-Request-ID": "bad id; DROP"})
    assert has_prefix(unsafe.headers["X-Request-ID"], IdPrefix.REQUEST)


async def test_crops_requires_authentication(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/crops")
    assert resp.status_code == 401
    assert resp.json()["error_code"] == "unauthenticated"


async def test_crops(api: AsyncClient, owner: dict[str, str]) -> None:
    headers = {"Authorization": f"Bearer {owner['access_token']}"}
    body = (await api.get("/api/v1/crops", headers=headers)).json()
    assert body["model_version"] == "1.0"
    assert {c["type"] for c in body["crops"]} == {
        "maize",
        "rice",
        "sorghum",
        "cassava",
        "yam",
        "cowpea",
    }
    maize = next(c for c in body["crops"] if c["type"] == "maize")
    assert maize["composite_weights"] == {"flood": 0.35, "drought": 0.40, "heat": 0.25}


async def test_coverage(client: AsyncClient) -> None:
    body = (await client.get("/api/v1/coverage")).json()
    assert body["countries"] == ["NG"]
    assert body["historical_years_allowed"] == [30]
