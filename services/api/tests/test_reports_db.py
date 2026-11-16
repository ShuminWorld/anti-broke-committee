import asyncio
import os
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from psycopg.rows import dict_row
from test_reports import URL, call

from abc_api.ingest import ingest
from abc_api.reports import create_report

pytestmark = pytest.mark.skipif(
    os.getenv("ABC_TEST_DB") != "1", reason="requires isolated PostgreSQL"
)


@pytest.fixture(autouse=True)
def clean_database():
    with psycopg.connect() as conn:
        conn.execute(
            "TRUNCATE reports,analysis_runs,backtest_runs,risk_runs,observations,"
            "source_fetch_runs,indicators RESTART IDENTITY CASCADE"
        )


def create():
    response = call()
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def test_empty_report_is_persisted_with_unknown_conditions_and_downloadable_evidence():
    assert call("GET").json()["items"] == []
    assert call("GET", URL + "/1").status_code == 404
    report = create()
    assert report["report_id"] > 0 and report["as_of_kst"].endswith("+09:00")
    assert report["validation_status"] == "EXPERIMENTAL"
    assert all(
        item["quality"] == "MISSING" for item in report["snapshot"]["overview"]["items"]
    )
    assert all(
        item["status"] == "UNKNOWN"
        for item in report["snapshot"]["risks"]["evaluations"]
    )
    assert (
        report["snapshot"]["analysis"] is None
        and report["snapshot"]["backtest"] is None
    )
    assert call("GET", URL + "/" + str(report["report_id"])).json() == report
    for extension in ("json", "csv", "xlsx"):
        response = call("GET", URL + f"/{report['report_id']}/export/{extension}")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert (
            f"abc-report-{report['report_id']}.{extension}"
            in response.headers["content-disposition"]
        )
    assert call("GET", URL + f"/{report['report_id']}/export/json").json() == report
    recent = call("GET", URL + "?limit=1").json()["items"]
    assert recent[0]["report_id"] == report["report_id"] and "snapshot" not in recent[0]


def test_report_does_not_fall_back_from_missing_or_change_after_new_revision():
    now = datetime.now(timezone.utc)
    today, yesterday = now.date(), (now - timedelta(days=1)).date()
    ingest("DFF", lambda _: f"observation_date,DFF\n{yesterday},4\n{today},.")
    report = create()
    item = report["snapshot"]["overview"]["items"][0]
    assert item["latest"]["value"] is None and item["previous"]["value"] == "4"
    assert item["change"] is None and item["quality"] == "MISSING"
    assert item["latest"]["revision_id"] > 0
    assert item["latest"]["available_at"] and item["indicator"]["source_url"]
    ingest("DFF", lambda _: f"observation_date,DFF\n{yesterday},4\n{today},4.25")
    updated = create()
    assert updated["snapshot"]["overview"]["items"][0]["change"] == "0.25"
    assert call("GET", URL + f"/{report['report_id']}").json() == report
    assert all(row["section"] and row["label"] for row in updated["rows"])
    with psycopg.connect() as conn:
        assert conn.execute("SELECT count(*) FROM risk_runs").fetchone()[0] == 0


def test_five_economies_have_distinct_snapshot_evidence_and_exports():
    series = {
        "US": "DFF",
        "KR": "IRSTCI01KRM156N",
        "JP": "IRSTCI01JPM156N",
        "CN": "IR3TIB01CNM156N",
        "EA": "ECBDFR",
    }
    for index, code in enumerate(series.values(), 1):
        ingest(code, lambda s, v=index: f"observation_date,{s}\n2020-01-01,{v}.25")
    report = create()
    items = report["snapshot"]["overview"]["items"]
    observed_items = [item for item in items if item["latest"] is not None]
    assert len(observed_items) == len(series)
    for item in observed_items:
        indicator = item["indicator"]
        assert indicator["id"] == series[indicator["country"]]
        assert item["latest"]["value"] and item["latest"]["fetch_run_id"]
        assert indicator["source_url"]
    for extension in ("csv", "xlsx"):
        response = call("GET", URL + f"/{report['report_id']}/export/{extension}")
        assert response.status_code == 200
        if extension == "xlsx":
            import io
            import zipfile

            with zipfile.ZipFile(io.BytesIO(response.content)) as workbook:
                text = workbook.read("xl/worksheets/sheet1.xml").decode()
        else:
            text = response.text
        assert all(code in text for code in series.values())


def test_latest_analysis_and_backtest_ids_metadata_are_frozen_in_report():
    with psycopg.connect() as conn:
        conn.execute("""INSERT INTO analysis_runs
            (algorithm_version,parameters,input_revision_ids,result)
            VALUES ('m3-monthly-v1','{"mode":"strict"}','[]',
            '{"status":"UNKNOWN","point_in_time_verified":false,"sample_count":0}')""")
        conn.execute("""INSERT INTO backtest_runs
            (algorithm_version,parameters,rule_definitions,result)
            VALUES ('m5-monthly-v1','{"mode":"strict"}','[]',
            '{"status":"UNKNOWN","point_in_time_verified":false,"definition":{},"splits":[]}')""")
    report = create()
    for key in ("analysis", "backtest"):
        summary = report["snapshot"][key]
        assert summary["run_id"] == 1
        assert summary["parameters"] == {"mode": "strict"}
        assert summary["validation_status"] == "EXPERIMENTAL"
        assert "input_revision_ids" not in summary


def test_concurrent_daily_snapshot_is_created_once_and_failed_snapshot_rolls_back():
    def once():
        with psycopg.connect(row_factory=dict_row) as conn:
            return create_report(conn, datetime.now(timezone.utc), "daily:2026-11-11")

    async def simultaneous():
        return await asyncio.gather(*(asyncio.to_thread(once) for _ in range(4)))

    results = asyncio.run(simultaneous())
    assert len({result["report_id"] for result in results}) == 1
    assert all(result == results[0] for result in results)
    with psycopg.connect() as conn:
        conn.execute(
            "ALTER TABLE reports ADD CONSTRAINT reject_snapshot CHECK (document='{}'::jsonb) NOT VALID"
        )
    try:
        assert call().status_code == 503
        with psycopg.connect() as conn:
            assert conn.execute("SELECT count(*) FROM reports").fetchone()[0] == 1
    finally:
        with psycopg.connect() as conn:
            conn.execute("ALTER TABLE reports DROP CONSTRAINT reject_snapshot")
