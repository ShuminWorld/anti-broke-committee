"""Run against an isolated migrated DB with ABC_TEST_DB=1."""

import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unittest.mock import patch

import httpx
import psycopg
import pytest

from abc_api.ingest import ingest
from abc_api.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("ABC_TEST_DB") != "1", reason="requires isolated PostgreSQL"
)


def count(table):
    with psycopg.connect() as conn:
        return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def get(url):
    async def request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.get(url)

    return asyncio.run(request())


def test_atomic_revision_idempotency_and_concurrency():
    payload = "observation_date,DFF\n2000-01-01,3.99\n2000-01-02,.\n"
    assert ingest("DFF", lambda _: payload)["changed"] == 2
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: ingest("DFF", lambda _: payload), range(2)))
    assert [r["changed"] for r in results] == [0, 0]
    assert count("observations") == 2
    revised = payload.replace("3.99", "4.00")
    assert ingest("DFF", lambda _: revised)["changed"] == 1
    assert count("observations") == 3
    with pytest.raises(ValueError):
        ingest("DFF", lambda _: revised + "2000-01-03,NaN\n")
    assert count("observations") == 3
    with psycopg.connect() as conn:
        assert conn.execute(
            "SELECT status,error FROM source_fetch_runs ORDER BY id DESC LIMIT 1"
        ).fetchone() == ("FAILED", "ValueError")
    # A storage failure after parsing must also roll back all successful writes.
    with psycopg.connect() as conn:
        conn.execute(
            "ALTER TABLE observations ADD CONSTRAINT inject_failure CHECK (observation_date <> '2000-01-04')"
        )
    with pytest.raises(psycopg.errors.CheckViolation):
        ingest("DFF", lambda _: "observation_date,DFF\n2000-01-03,5\n2000-01-04,6\n")
    assert count("observations") == 3
    with psycopg.connect() as conn:
        conn.execute("ALTER TABLE observations DROP CONSTRAINT inject_failure")
    kr = ingest(
        "IRSTCI01KRM156N",
        lambda _: "observation_date,IRSTCI01KRM156N\n2000-01-01,4.760\n",
    )
    assert kr["changed"] == 1
    result = get("/api/v1/series/DFF?limit=1")
    assert result.status_code == 200
    data = result.json()
    assert data["items"][0]["value"] == "4.00"
    assert data["items"][0]["available_at"] == data["items"][0]["retrieved_at"]
    assert data["items"][0]["release_at"] is None
    assert not data["point_in_time_verified"]
    assert data["freshness"] == "STALE"
    assert data["has_more"]
    assert get("/api/v1/series/DFF?limit=0").status_code == 422
    assert get("/api/v1/series/DFF?start=2020-01-01&end=2000-01-01").status_code == 422
    assert get("/api/v1/series/unknown").status_code == 404
    assert get("/api/v1/indicators").json()["total"] == 2


def test_database_unavailable_does_not_leak_details():
    with patch(
        "abc_api.series.psycopg.connect", side_effect=psycopg.OperationalError("secret")
    ):
        result = get("/api/v1/series/DFF")
    assert result.status_code == 503
    assert "secret" not in result.text


def test_latest_missing_revision_ignores_superseded_value():
    today = date.today().isoformat()
    ingest("DFF", lambda _: f"observation_date,DFF\n{today},4.00\n")
    assert get("/api/v1/series/DFF").json()["freshness"] == "CURRENT"
    ingest("DFF", lambda _: f"observation_date,DFF\n{today},.\n")
    result = get("/api/v1/series/DFF").json()
    assert result["freshness"] == "STALE"
    assert result["latest_observation_date"] == "2000-01-01"


def test_omitted_interior_date_is_rejected():
    before = count("observations")
    with pytest.raises(ValueError, match="omitted"):
        ingest("DFF", lambda _: "observation_date,DFF\n2000-01-01,4.00\n2000-01-03,5\n")
    assert count("observations") == before
