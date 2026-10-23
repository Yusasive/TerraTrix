import json

import pytest
import structlog

from app.core.logging import REDACTED, configure_logging, redact


def test_redact_nested_and_case_insensitive() -> None:
    event = {
        "event": "report_created",
        "org_id": "org_1",
        "Latitude": 9.082,
        "payload": {"longitude": 8.67, "client_reference": "LN-1", "crop": "maize"},
        "rows": [{"lat": 1.0, "lng": 2.0}],
        "headers": {"Authorization": "Bearer tt_live_x"},
    }
    out = redact(event)
    assert out["Latitude"] == REDACTED
    assert out["payload"] == {"longitude": REDACTED, "client_reference": REDACTED, "crop": "maize"}
    assert out["rows"] == [{"lat": REDACTED, "lng": REDACTED}]
    assert out["headers"]["Authorization"] == REDACTED
    assert out["org_id"] == "org_1"


def test_rendered_log_line_never_contains_coordinates(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO", json=True)
    structlog.get_logger("t").info("scored", latitude=9.082011, body={"longitude": 8.675311})
    line = capsys.readouterr().out.strip().splitlines()[-1]
    assert "9.082011" not in line
    assert "8.675311" not in line
    assert json.loads(line)["latitude"] == REDACTED
