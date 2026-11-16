import asyncio
import json
import os
from datetime import datetime, timezone
from unittest.mock import patch

import httpx
import psycopg
import pytest

from abc_api.main import app
from abc_api.operations import read_backup


def get_snapshot():
    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://ops"
        ) as client:
            return await client.get("/api/v1/operations")

    return asyncio.run(run())


def test_backup_state_is_bounded_and_contains_only_operational_metadata(tmp_path):
    path = tmp_path / "backup.json"
    assert read_backup(path).status == "UNKNOWN"
    now = datetime.now(timezone.utc).isoformat()
    path.write_text(
        json.dumps(
            {
                "status": "SUCCESS",
                "started_at": now,
                "finished_at": now,
                "last_success_at": now,
                "replica_verified": True,
                "restore_verified": True,
                "private_path": "secret",
            }
        )
    )
    backup = read_backup(path)
    assert (
        backup.status == "SUCCESS"
        and backup.replica_verified
        and backup.restore_verified
    )
    assert "secret" not in backup.model_dump_json()
    for data in (
        "broken",
        "a" * 8193,
        '{"status":"FAILED","started_at":null,"error_code":"secret"}',
    ):
        path.write_text(data)
        assert read_backup(path).error_code == "BACKUP_STATE_UNREADABLE"


def test_operations_unavailable_omits_database_details():
    with patch("psycopg.connect", side_effect=psycopg.OperationalError("secret")):
        response = get_snapshot()
    assert response.status_code == 503 and "secret" not in response.text
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.skipif(
    os.getenv("ABC_TEST_DB") != "1", reason="requires isolated PostgreSQL"
)
def test_operations_integrates_failure_recovery_and_stale_observation(tmp_path):
    with psycopg.connect() as conn:
        conn.execute(
            "TRUNCATE job_failures, reports, analysis_runs, backtest_runs, risk_runs, "
            "source_fetch_runs, indicators, notification_deliveries, notification_state CASCADE"
        )
        conn.execute("INSERT INTO indicators (id,metadata) VALUES ('DFF','{}')")
        run = conn.execute("""
            INSERT INTO source_fetch_runs (indicator_id,retrieved_at,status,error,raw_response)
            VALUES ('DFF',now()-interval '2 days','FAILED','ValueError','secret'),
            ('DFF',now(),'SUCCEEDED',null,'secret') RETURNING id
        """).fetchall()[-1][0]
        conn.execute(
            """
            INSERT INTO observations(indicator_id,observation_date,value,quality,
               retrieved_at,available_at,fetch_run_id)
            VALUES ('DFF','2000-01-01',1,'PROVISIONAL',now(),now(),%s)
        """,
            (run,),
        )
    from abc_api.job_history import record_job_failures

    dependency = record_job_failures("analysis")()
    next(dependency)
    with pytest.raises(RuntimeError, match="secret"):
        dependency.throw(RuntimeError("secret"))
    with patch("abc_api.operations.BACKUP_STATE", tmp_path / "missing"):
        response = get_snapshot()
    assert (
        response.status_code == 200 and response.headers["cache-control"] == "no-store"
    )
    assert "secret" not in response.text
    data = response.json()
    jobs = {j["id"]: j for j in data["jobs"]}
    assert jobs["collect:DFF"]["status"] == "SUCCESS"
    assert (
        jobs["collect:DFF"]["last_failure_at"]
        and jobs["collect:DFF"]["error_code"] == "SOURCE_INVALID_DATA"
    )
    assert (
        jobs["analysis"]["status"] == "FAILED"
        and jobs["analysis"]["error_code"] == "EXECUTION_FAILED"
    )
    assert jobs["telegram"]["status"] == "UNKNOWN"
    freshness = {i["id"]: i["freshness"] for i in data["indicators"]}
    assert freshness == {
        "DFF": "STALE",
        "IRSTCI01KRM156N": "MISSING",
        "IRSTCI01JPM156N": "MISSING",
        "IR3TIB01CNM156N": "MISSING",
        "ECBDFR": "MISSING",
        "DGS10": "MISSING",
        "NASDAQCOM": "MISSING",
        "KOSPI": "MISSING",
        "GOLD_KRW": "MISSING",
    }
