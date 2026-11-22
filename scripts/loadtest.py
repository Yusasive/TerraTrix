#!/usr/bin/env python3
"""Load check for POST /risk-report: `uv run python scripts/loadtest.py http://localhost:8000 --keys tt_test_a,tt_test_b`.

M1 exit criterion: 20 requests per second for 10 minutes with p95 under 500 ms and under 0.1%
errors. Requests go out at a fixed rate whatever the answers' speed (an open-loop test, so a
slow server shows up as latency, not as fewer requests). Points are drawn from the QA reference
locations and every crop. Each API key is rate-limited by design (60 a minute for a test key),
so give it enough keys: rate / 1 per second each, e.g. 20 keys for 20 requests per second.

  --login EMAIL:PASSWORD --make-keys N   create N test keys for that dashboard user first

Exits 1 if a threshold is missed. Server errors and network failures count as errors; 429
(throttled) is counted separately and also fails the run, since it means too few keys.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import itertools
import random
import statistics
import sys
import time
from pathlib import Path

import httpx

CROPS = ("maize", "rice", "sorghum", "cassava", "yam", "cowpea")
REFERENCE = Path(__file__).resolve().parents[1] / "pipeline" / "qa" / "reference_locations.csv"


def load_points() -> list[tuple[float, float]]:
    with REFERENCE.open(encoding="utf-8", newline="") as fh:
        return [(float(r["latitude"]), float(r["longitude"])) for r in csv.DictReader(fh)]


async def make_keys(base: str, login: str, count: int) -> list[str]:
    email, _, password = login.partition(":")
    async with httpx.AsyncClient(base_url=base, timeout=20) as client:
        session = (
            await client.post("/api/v1/auth/login", json={"email": email, "password": password})
        ).json()
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        keys = []
        for i in range(count):
            resp = await client.post(
                "/api/v1/api-keys",
                json={"label": f"loadtest-{i}", "environment": "test"},
                headers=headers,
            )
            resp.raise_for_status()
            keys.append(resp.json()["key"])
        return keys


async def run(base: str, keys: list[str], rate: float, seconds: float) -> dict[str, object]:
    points = load_points()
    rng = random.Random(7)  # noqa: S311 (picks test points, not a secret)
    latencies: list[float] = []
    statuses: dict[str, int] = {}
    pick_key = itertools.cycle(keys)

    async with httpx.AsyncClient(
        base_url=base, timeout=30, limits=httpx.Limits(max_connections=200)
    ) as client:

        async def one(key: str, lat: float, lng: float, crop: str) -> None:
            started = time.perf_counter()
            try:
                resp = await client.post(
                    "/api/v1/risk-report",
                    json={"latitude": lat, "longitude": lng, "crop_type": crop},
                    headers={"Authorization": f"Bearer {key}"},
                )
                label = str(resp.status_code)
            except httpx.HTTPError as exc:
                label = type(exc).__name__
            latencies.append((time.perf_counter() - started) * 1000)
            statuses[label] = statuses.get(label, 0) + 1

        tasks: set[asyncio.Task[None]] = set()
        interval = 1.0 / rate
        start = time.perf_counter()
        for n in range(int(rate * seconds)):
            delay = start + n * interval - time.perf_counter()
            if delay > 0:
                await asyncio.sleep(delay)
            lat, lng = rng.choice(points)
            task = asyncio.create_task(one(next(pick_key), lat, lng, rng.choice(CROPS)))
            tasks.add(task)
            task.add_done_callback(tasks.discard)
        await asyncio.gather(*tasks)
        elapsed = time.perf_counter() - start

    ordered = sorted(latencies)
    pct = lambda p: ordered[min(len(ordered) - 1, int(p * len(ordered)))]  # noqa: E731
    ok = statuses.get("201", 0)
    throttled = statuses.get("429", 0)
    errors = sum(
        n for s, n in statuses.items() if s not in ("201", "429") and not s.startswith("4")
    )
    client_errors = sum(n for s, n in statuses.items() if s.startswith("4") and s != "429")
    return {
        "requests": len(latencies),
        "seconds": round(elapsed, 1),
        "rate": round(len(latencies) / elapsed, 1),
        "ok": ok,
        "throttled": throttled,
        "client_errors": client_errors,
        "errors": errors,
        "error_rate": errors / max(1, len(latencies)),
        "p50": pct(0.50),
        "p95": pct(0.95),
        "p99": pct(0.99),
        "max": ordered[-1],
        "mean": statistics.fmean(latencies),
        "statuses": statuses,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base_url")
    parser.add_argument("--keys", default="", help="comma-separated tt_test_ keys")
    parser.add_argument("--login", help="EMAIL:PASSWORD of a dashboard user (with --make-keys)")
    parser.add_argument("--make-keys", type=int, default=0)
    parser.add_argument("--rate", type=float, default=20.0, help="requests per second")
    parser.add_argument("--seconds", type=float, default=600.0)
    parser.add_argument("--p95-ms", type=float, default=500.0)
    parser.add_argument("--max-error-rate", type=float, default=0.001)
    args = parser.parse_args()

    keys = [k for k in args.keys.split(",") if k]
    if args.make_keys:
        if not args.login:
            parser.error("--make-keys needs --login")
        keys += asyncio.run(make_keys(args.base_url.rstrip("/"), args.login, args.make_keys))
    if not keys:
        parser.error("give --keys, or --login with --make-keys")
    if any(not k.startswith("tt_test_") for k in keys):
        parser.error("refusing to load-test with a live key")
    if len(keys) * 1.0 < args.rate * 0.95:
        print(
            f"note: {len(keys)} keys allow about {len(keys)} requests per second; expect throttling"
        )

    r = asyncio.run(run(args.base_url.rstrip("/"), keys, args.rate, args.seconds))
    print(f"{r['requests']} requests in {r['seconds']} s ({r['rate']}/s)  statuses {r['statuses']}")
    print(
        f"latency ms: p50 {r['p50']:.0f}  p95 {r['p95']:.0f}  p99 {r['p99']:.0f}  "
        f"max {r['max']:.0f}  mean {r['mean']:.0f}"
    )
    failed = []
    if r["p95"] > args.p95_ms:  # type: ignore[operator]
        failed.append(f"p95 {r['p95']:.0f} ms > {args.p95_ms:.0f} ms")
    if r["error_rate"] > args.max_error_rate:  # type: ignore[operator]
        failed.append(f"error rate {r['error_rate']:.3%} > {args.max_error_rate:.1%}")
    if r["throttled"]:
        failed.append(f"{r['throttled']} requests throttled: use more keys")
    if r["client_errors"]:
        failed.append(f"{r['client_errors']} unexpected 4xx answers")
    print("PASS" if not failed else "FAILED: " + "; ".join(failed))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
