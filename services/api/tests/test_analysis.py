import asyncio
from unittest.mock import MagicMock, patch

import httpx
import psycopg
import pytest

from abc_api.main import app

REQUEST = {
    "x_id": "DFF",
    "y_id": "IRSTCI01KRM156N",
    "start": "2000-01-01",
    "end": "2000-04-30",
}
EMPTY_RESULT = {
    "status": "UNKNOWN",
    "reason": "INSUFFICIENT_PAIRS",
    "point_in_time_verified": False,
    "sample_count": 0,
    "used_start": None,
    "used_end": None,
    "pearson": None,
    "spearman": None,
    "pairs": [],
    "rolling": [],
    "lags": [],
    "warnings": ["No usable observations."],
    "input_revision_ids": [],
}


def post(body):
    async def request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.post("/api/v1/analysis/correlation", json=body)

    return asyncio.run(request())


@pytest.mark.parametrize(
    "change",
    [
        {"x_id": "unknown"},
        {"y_id": "DFF"},
        {"start": "1999-12-31"},
        {"end": "2000-01-01", "start": "2000-02-01"},
        {"end": "2999-01-01"},
        {"window": 2},
        {"max_lag": 13},
        {"mode": "invented"},
        {"transform": "invented"},
        {"unused": True},
    ],
)
def test_invalid_analysis_never_opens_database(change):
    with patch("abc_api.analysis.psycopg.connect") as connect:
        result = post(REQUEST | change)
    assert result.status_code == 422
    connect.assert_not_called()


def test_analysis_database_failure_is_safe():
    with patch(
        "abc_api.analysis.psycopg.connect",
        side_effect=psycopg.OperationalError("password=secret"),
    ):
        result = post(REQUEST)
    assert result.status_code == 503
    assert "secret" not in result.text


def test_unknown_analysis_is_recorded_with_parameters_and_metadata():
    connection = MagicMock()
    connection.execute.return_value.fetchall.return_value = []
    connection.execute.return_value.fetchone.return_value = {"id": 17}
    with (
        patch("abc_api.analysis.psycopg.connect") as connect,
        patch("abc_api.analysis.analyze", return_value=EMPTY_RESULT) as analyze,
    ):
        connect.return_value.__enter__.return_value = connection
        result = post(REQUEST)
    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    payload = result.json()
    assert payload["run_id"] == 17
    assert payload["status"] == "UNKNOWN"
    assert payload["parameters"]["mode"] == "strict"
    assert payload["parameters"]["transform"] == "difference"
    assert payload["x_indicator"]["source"] == "FRED"
    assert payload["y_indicator"]["country"] == "KR"
    assert payload["algorithm_version"] == "m3-monthly-v1"
    analyze.assert_called_once()
    assert "REPEATABLE READ" in connection.execute.call_args_list[0].args[0]
    saved = connection.execute.call_args_list[-1].args[1]
    assert saved[1].obj["x_id"] == "DFF"
    assert saved[3].obj["x_indicator"]["unit"] == "percent"
    assert "run_id" not in saved[3].obj
