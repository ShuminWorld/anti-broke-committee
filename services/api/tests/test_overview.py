import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

import httpx
import psycopg

from abc_api.main import app


def get_overview():
    async def request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.get("/api/v1/overview")

    return asyncio.run(request())


def test_empty_overview_keeps_catalog_and_explicit_missing():
    connection = MagicMock()
    connection.__enter__.return_value.execute.return_value.fetchall.return_value = []
    with patch("abc_api.series.psycopg.connect", return_value=connection):
        response = get_overview()
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 9
    assert {item["indicator"]["country"] for item in data["items"]} == {
        "US",
        "KR",
        "JP",
        "CN",
        "EA",
        "GLOBAL",
    }
    assert all(item["latest"] is None for item in data["items"])
    assert all(item["freshness"] == "MISSING" for item in data["items"])


def test_overview_preserves_decimal_and_missing_without_fallback():
    now = datetime.now(timezone.utc)
    row = {
        "indicator_id": "DFF",
        "observation_date": now.date(),
        "value": Decimal("3.880"),
        "quality": "PROVISIONAL",
        "release_at": None,
        "retrieved_at": now,
        "available_at": now,
        "point_in_time_verified": False,
        "fetch_run_id": 1,
        "revision_id": 2,
    }
    connection = MagicMock()
    connection.__enter__.return_value.execute.return_value.fetchall.return_value = [row]
    with patch("abc_api.series.psycopg.connect", return_value=connection):
        data = get_overview().json()
    assert data["items"][0]["latest"]["value"] == "3.880"
    assert data["items"][0]["freshness"] == "CURRENT"
    assert data["items"][1]["latest"] is None
    assert data["items"][1]["freshness"] == "MISSING"


def test_overview_database_failure_is_safe_503():
    with patch(
        "abc_api.series.psycopg.connect",
        side_effect=psycopg.OperationalError("private credentials"),
    ):
        response = get_overview()
    assert response.status_code == 503
    assert response.json() == {"detail": "Data store unavailable"}
