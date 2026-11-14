import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import psycopg
import pytest

from abc_api.risk_schedule import run_due

pytestmark = pytest.mark.skipif(
    os.getenv("ABC_TEST_DB") != "1", reason="requires isolated PostgreSQL"
)


@pytest.fixture(autouse=True)
def clean():
    with psycopg.connect() as conn:
        conn.execute("TRUNCATE job_failures,risk_runs,risk_events,risk_rules CASCADE")


def test_parallel_workers_and_restart_reuse_latest_risk_run():
    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(lambda _: run_due(), range(4)))
    assert statuses.count("SUCCESS") == 1
    assert set(statuses) <= {"BUSY", "NOT_DUE", "SUCCESS"}
    assert run_due() == "NOT_DUE"
    with psycopg.connect() as conn:
        assert conn.execute("SELECT count(*) FROM risk_runs").fetchone()[0] == 1
        conn.execute("UPDATE risk_runs SET evaluated_at=now()-interval '11 minutes'")
    assert run_due() == "SUCCESS"


def test_failure_rolls_back_partial_work_and_throttles_restarts():
    def fail_after_writing(conn):
        conn.execute("INSERT INTO risk_runs(evaluated_at) VALUES (now())")
        raise ValueError("private failure")

    with patch("abc_api.risk_schedule.evaluate_locked", side_effect=fail_after_writing):
        assert run_due() == "FAILED"
    assert run_due() == "NOT_DUE"
    with psycopg.connect() as conn:
        assert conn.execute("SELECT count(*) FROM risk_runs").fetchone()[0] == 0
        assert conn.execute("SELECT job,error_code FROM job_failures").fetchall() == [
            ("risk", "EXECUTION_FAILED")
        ]
        conn.execute("UPDATE job_failures SET failed_at=now()-interval '3 minutes'")
    assert run_due() == "SUCCESS"
