#!/usr/bin/env python3
"""Smoke test for a running API: `python scripts/smoke.py http://localhost:8000 [--api-key tt_test_...]`.

Standard library only, so it runs anywhere (CI, a laptop, a deploy job). Without a key it
checks that the service is up, talks to its database and Redis, and rejects anonymous
callers in the documented error format. With a *test* key it also creates a sandbox
report for a location in Kano and checks the shape and ranges of the answer.
Exits 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any

KANO = {"latitude": 12.000123, "longitude": 8.520456, "crop_type": "maize"}


def call(
    base: str, method: str, path: str, *, body: Any = None, key: str | None = None
) -> tuple[int, Any]:
    if not base.startswith(("http://", "https://")):
        raise ValueError("the base URL must start with http:// or https://")
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(base + path, data=data, method=method)  # noqa: S310
    request.add_header("Content-Type", "application/json")
    if key:
        request.add_header("Authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(request, timeout=20) as resp:  # noqa: S310
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw)
        except ValueError:
            return exc.code, raw.decode(errors="replace")


class Checks:
    def __init__(self) -> None:
        self.failures: list[str] = []

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        print(f"  {'ok  ' if ok else 'FAIL'} {name}{'' if ok else f': {detail}'}")
        if not ok:
            self.failures.append(name)


def wait_for_health(base: str, seconds: int) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if call(base, "GET", "/api/v1/health")[0] == 200:
                return True
        except OSError:
            pass
        time.sleep(2)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base_url")
    parser.add_argument("--api-key", help="a tt_test_ key; enables the sandbox report check")
    parser.add_argument("--wait", type=int, default=60, help="seconds to wait for /health")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    c = Checks()

    print(f"smoke test: {base}")
    if not wait_for_health(base, args.wait):
        print(f"  FAIL health: no 200 from {base}/api/v1/health within {args.wait}s")
        return 1
    status, health = call(base, "GET", "/api/v1/health")
    c.check("health", status == 200 and health.get("status") == "ok", str(health))

    # Needs Postgres and Redis: the service looks the user up and counts the attempt.
    status, err = call(
        base,
        "POST",
        "/api/v1/auth/login",
        body={"email": "smoke-test@example.com", "password": "not a real passphrase"},
    )
    c.check(
        "database and redis reachable (login rejects an unknown user)",
        status == 401 and isinstance(err, dict) and err.get("error_code") == "invalid_credentials",
        f"{status} {err}",
    )

    status, err = call(base, "POST", "/api/v1/risk-report", body=KANO)
    c.check(
        "anonymous report request is refused in the documented format",
        status == 401 and isinstance(err, dict) and "error_code" in err and "type" in err,
        f"{status} {err}",
    )

    if args.api_key:
        if not args.api_key.startswith("tt_test_"):
            print("  FAIL refusing to run the report check with a live key")
            return 1
        status, resp = call(base, "POST", "/api/v1/risk-report", body=KANO, key=args.api_key)
        data = resp.get("data", {}) if isinstance(resp, dict) else {}
        c.check("sandbox report is created", status == 201 and "report_id" in data, f"{status}")
        if status == 201:
            blocks = data.get("breakdown", {})
            scores = {k: v.get("score") for k, v in blocks.items()}
            c.check(
                "drought score present and within 0..100",
                isinstance(scores.get("drought_risk"), int) and 0 <= scores["drought_risk"] <= 100,
                str(scores),
            )
            c.check("report is a sandbox report", data.get("livemode") is False)
            c.check(
                "exact coordinates are returned only to the caller, rounded in storage",
                data.get("location", {}).get("latitude") == KANO["latitude"],
            )
            status, again = call(
                base, "GET", f"/api/v1/risk-report/{data['report_id']}", key=args.api_key
            )
            stored = again.get("data", {}).get("location", {}) if isinstance(again, dict) else {}
            c.check(
                "stored report keeps 3 decimals only", stored.get("latitude") == 12.0, str(stored)
            )

    print("PASS" if not c.failures else f"FAILED: {', '.join(c.failures)}")
    return 0 if not c.failures else 1


if __name__ == "__main__":
    sys.exit(main())
