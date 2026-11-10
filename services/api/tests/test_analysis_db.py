"""Transactional analysis API tests using isolated PostgreSQL fixtures."""

import asyncio
import calendar
import os
from datetime import date
from unittest.mock import patch

import httpx
import psycopg
import pytest
from pydantic import ValidationError

from abc_api.ingest import ingest
from abc_api.main import app

pytestmark = pytest.mark.skipif(
    os.getenv("ABC_TEST_DB") != "1", reason="requires isolated PostgreSQL"
)

REQUEST = {
    "x_id": "DFF",
    "y_id": "IRSTCI01KRM156N",
    "start": "2000-01-01",
    "end": "2000-04-30",
    "mode": "retrospective",
    "transform": "level",
    "window": 3,
    "max_lag": 1,
}


@pytest.fixture(autouse=True)
def clean_database():
    with psycopg.connect() as conn:
        conn.execute(
            "TRUNCATE analysis_runs, observations, source_fetch_runs, indicators "
            "RESTART IDENTITY CASCADE"
        )


def post(body):
    async def request():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.post("/api/v1/analysis/correlation", json=body)

    return asyncio.run(request())


def seed():
    daily = ["observation_date,DFF"]
    monthly = ["observation_date,IRSTCI01KRM156N"]
    for month, value in enumerate((1, 3, 2, 4), 1):
        for day in range(1, calendar.monthrange(2000, month)[1] + 1):
            daily.append(f"{date(2000, month, day)},{value}")
        monthly.append(f"{date(2000, month, 1)},{value * 2}")
    ingest("DFF", lambda _: "\n".join(daily))
    ingest("IRSTCI01KRM156N", lambda _: "\n".join(monthly))


def test_retrospective_result_and_execution_evidence_are_persisted():
    seed()
    response = post(REQUEST)
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "OK"
    assert result["sample_count"] == 4
    assert result["pearson"] == pytest.approx(1, abs=1e-12)
    assert result["spearman"] == pytest.approx(1, abs=1e-12)
    assert result["used_start"] == "2000-01-01"
    assert result["used_end"] == "2000-04-01"
    assert not result["point_in_time_verified"]
    assert result["input_revision_ids"]
    with psycopg.connect() as conn:
        row = conn.execute(
            "SELECT parameters,input_revision_ids,result FROM analysis_runs WHERE id=%s",
            (result["run_id"],),
        ).fetchone()
    assert row[0] == REQUEST
    assert row[1] == result["input_revision_ids"]
    assert row[2]["pairs"] == result["pairs"]
    assert row[2]["x_indicator"]["definition"]
    assert row[2]["algorithm_version"] == result["algorithm_version"]
    assert len(result["lags"]) == 3


def test_strict_history_does_not_backdate_later_collection():
    seed()
    result = post(REQUEST | {"mode": "strict"}).json()
    assert result["status"] == "UNKNOWN"
    assert result["sample_count"] == 0
    assert result["pearson"] is None
    assert not result["point_in_time_verified"]
    with psycopg.connect() as conn:
        assert conn.execute("SELECT count(*) FROM analysis_runs").fetchone()[0] == 1


def test_verified_availability_uses_only_eligible_revision():
    seed()
    with psycopg.connect() as conn:
        conn.execute(
            "UPDATE observations SET available_at=observation_date::timestamp AT TIME ZONE 'UTC', "
            "point_in_time_verified=true"
        )
        old = conn.execute(
            "SELECT id, fetch_run_id FROM observations "
            "WHERE indicator_id='IRSTCI01KRM156N' AND observation_date='2000-04-01'"
        ).fetchone()
        revision_run = conn.execute(
            """INSERT INTO source_fetch_runs
               (indicator_id,retrieved_at,status)
               VALUES ('IRSTCI01KRM156N','2001-01-01','SUCCEEDED') RETURNING id"""
        ).fetchone()[0]
        revised = conn.execute(
            """INSERT INTO observations
               (indicator_id,observation_date,value,quality,retrieved_at,available_at,
                point_in_time_verified,fetch_run_id)
               VALUES ('IRSTCI01KRM156N','2000-04-01',100,'PROVISIONAL',
               '2001-01-01','2001-01-01',true,%s) RETURNING id""",
            (revision_run,),
        ).fetchone()[0]
    strict = post(REQUEST | {"mode": "strict"}).json()
    retrospective = post(REQUEST).json()
    assert strict["point_in_time_verified"]
    assert strict["pairs"][-1]["y"] == 8
    assert old[0] in strict["input_revision_ids"]
    assert revised not in strict["input_revision_ids"]
    assert retrospective["pairs"][-1]["y"] == 100
    assert not retrospective["point_in_time_verified"]


def test_storage_failure_does_not_commit_partial_execution():
    seed()
    with psycopg.connect() as conn:
        conn.execute(
            "ALTER TABLE analysis_runs ADD CONSTRAINT inject_failure "
            "CHECK (algorithm_version <> 'm3-monthly-v1')"
        )
    try:
        response = post(REQUEST)
        assert response.status_code == 503
        with psycopg.connect() as conn:
            assert conn.execute("SELECT count(*) FROM analysis_runs").fetchone()[0] == 0
    finally:
        with psycopg.connect() as conn:
            conn.execute("ALTER TABLE analysis_runs DROP CONSTRAINT inject_failure")


def test_nonfinite_engine_result_is_rejected_before_storage():
    seed()
    baseline = post(REQUEST).json()
    wrapper_fields = {
        "run_id",
        "algorithm_version",
        "parameters",
        "x_indicator",
        "y_indicator",
    }
    invalid = {
        key: value for key, value in baseline.items() if key not in wrapper_fields
    }
    invalid["pearson"] = float("nan")
    with patch("abc_api.analysis.analyze", return_value=invalid):
        with pytest.raises(ValidationError):
            post(REQUEST)
    with psycopg.connect() as conn:
        assert conn.execute("SELECT count(*) FROM analysis_runs").fetchone()[0] == 1
