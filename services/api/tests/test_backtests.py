import asyncio
from unittest.mock import patch

import httpx
import psycopg
import pytest

from abc_api.main import app

URL = "/api/v1/backtests"
REQUEST = {"start": "2000-01-01", "end": "2003-12-31"}


def call(method, path=URL, body=None):
    async def send():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.request(method, path, json=body)

    return asyncio.run(send())


@pytest.mark.parametrize(
    "change",
    [
        {"start": "1999-01-01"},
        {"start": "2004-01-01"},
        {"start": "2003-12-02"},
        {"end": "2999-12-31"},
        {"mode": "future"},
        {"rule_id": "all"},
        {"tune_threshold": 0.5},
    ],
)
def test_invalid_request_stops_before_database(change):
    with patch("abc_api.backtests.database") as connect:
        assert call("POST", body=REQUEST | change).status_code == 422
    connect.assert_not_called()


@pytest.mark.parametrize(
    "suffix",
    ["?limit=0", "?limit=101", "?offset=-1", "/0", "/bad", "/9223372036854775808"],
)
def test_bounded_history_arguments(suffix):
    with patch("abc_api.backtests.database") as connect:
        assert call("GET", URL + suffix).status_code == 422
    connect.assert_not_called()


@pytest.mark.parametrize(
    "method,path", [("POST", URL), ("GET", URL), ("GET", URL + "/1")]
)
def test_store_error_is_generic(method, path):
    with patch(
        "abc_api.backtests.database",
        side_effect=psycopg.OperationalError("secret data"),
    ):
        response = call(method, path, REQUEST if method == "POST" else None)
    assert response.status_code == 503
    assert "secret" not in response.text
