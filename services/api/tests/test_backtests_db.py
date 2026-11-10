import os
from unittest.mock import patch

import psycopg
import pytest
from test_backtests import REQUEST, URL, call

from abc_api.ingest import ingest

pytestmark = pytest.mark.skipif(
    os.getenv("ABC_TEST_DB") != "1", reason="requires isolated PostgreSQL"
)
KR = "IRSTCI01KRM156N"


@pytest.fixture(autouse=True)
def clean_database():
    with psycopg.connect() as conn:
        conn.execute(
            "TRUNCATE backtest_runs,observations,source_fetch_runs,indicators "
            "RESTART IDENTITY CASCADE"
        )


def seed():
    data = ["observation_date," + KR]
    for year in range(2000, 2004):
        for month in range(1, 13):
            data.append(f"{year}-{month:02d}-01,{1 + month % 4}")
    ingest(KR, lambda _: "\n".join(data))


def run(**parameters):
    response = call("POST", body=REQUEST | parameters)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def test_empty_strict_run_and_paged_history_retrieve_saved_result():
    assert call("GET").json()["items"] == []
    assert call("GET", URL + "/1").status_code == 404
    one = run()
    assert one["result"]["status"] == "UNKNOWN"
    assert one["parameters"]["mode"] == "strict"
    two = run(rule_id="rates-confirmation")
    assert len(two["rule_definitions"]) == 3
    recent = call("GET", URL + "?limit=1").json()["items"]
    assert len(recent) == 1 and recent[0]["run_id"] == two["run_id"]
    page = call("GET", URL + "?limit=1&offset=1").json()
    assert page["items"][0]["run_id"] == one["run_id"]
    assert "result" not in page["items"][0]
    assert call("GET", URL + "/" + str(one["run_id"])).json() == one


def test_revision_evidence_with_strict_retrospective_and_warmup():
    seed()
    params = {"rule_id": "kr-call-rise", "start": "2001-01-01"}
    strict = run(**params)
    assert strict["result"]["status"] == "UNKNOWN"
    assert not strict["result"]["predictor_revision_ids"]
    retrospective = run(**params, mode="retrospective")
    result = retrospective["result"]
    assert not result["point_in_time_verified"]
    assert result["status"] == "OK"
    assert result["outcome_revision_ids"]
    with psycopg.connect() as conn:
        preperiod_ids = conn.execute(
            "SELECT id FROM observations WHERE observation_date<'2001-01-01'"
        ).fetchall()
        assert set(result["predictor_revision_ids"]).intersection(
            r[0] for r in preperiod_ids
        )
        conn.execute(
            "UPDATE observations SET available_at=observation_date::timestamptz,"
            "point_in_time_verified=true"
        )
        conn.execute(
            "UPDATE observations SET release_at='2999-01-01' WHERE observation_date='2002-01-01'"
        )
        future = conn.execute(
            "SELECT id FROM observations WHERE observation_date='2002-01-01'"
        ).fetchone()[0]
    current = run(**params)["result"]
    assert (
        current["predictor_revision_ids"]
        and future not in current["input_revision_ids"]
    )
    assert call("GET", URL + "/" + str(retrospective["run_id"])).json() == retrospective


def test_revision_cap_and_storage_failure_leave_no_partial_runs():
    seed()
    with patch("abc_api.backtests.MAX_INPUT_REVISIONS", 2):
        assert call("POST", body=REQUEST).status_code == 422
    with psycopg.connect() as conn:
        conn.execute(
            "ALTER TABLE backtest_runs ADD CONSTRAINT reject_m5 CHECK (algorithm_version <> 'm5-monthly-v1')"
        )
    try:
        assert call("POST", body=REQUEST).status_code == 503
        assert call("GET").json()["items"] == []
    finally:
        with psycopg.connect() as conn:
            conn.execute("ALTER TABLE backtest_runs DROP CONSTRAINT reject_m5")
