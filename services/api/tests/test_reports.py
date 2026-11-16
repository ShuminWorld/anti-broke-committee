import asyncio
import csv
import io
import json
import zipfile
from datetime import datetime, timezone
from unittest.mock import patch
from xml.etree.ElementTree import fromstring

import httpx
import psycopg
import pytest

from abc_api.catalog import CATALOG
from abc_api.main import app
from abc_api.report_exports import (
    display_unit,
    export_csv,
    export_json,
    export_xlsx,
    report_rows,
)
from abc_api.reports import _overview

URL = "/api/v1/reports"
NOW = datetime(2026, 11, 10, tzinfo=timezone.utc)


def call(method="POST", path=URL, body=None):
    async def send():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.request(method, path, json=body)

    return asyncio.run(send())


def observed(day, value, quality="PROVISIONAL"):
    return {
        "indicator_id": "DFF",
        "observation_date": day,
        "value": value,
        "quality": quality,
    }


def test_latest_missing_or_invalid_never_creates_change_from_older_values():
    older = observed("2026-11-08", "4")
    for latest in (
        observed("2026-11-09", None, "MISSING"),
        observed("2026-11-09", "5", "INVALID"),
    ):
        item = _overview([latest, older], NOW)["items"][0]
        assert item["quality"] == latest["quality"]
        assert item["change"] is None
        assert item["latest"] == latest
    gap = _overview([observed("2026-11-10", "5"), older], NOW)["items"][0]
    assert gap["change"] is None
    adjacent = _overview([observed("2026-11-09", "5.125"), older], NOW)["items"][0]
    assert adjacent["change"] == "1.125"
    stale = _overview([observed("2026-10-01", "5"), older], NOW)["items"][1]
    assert stale["quality"] == "MISSING"
    stale = _overview([observed("2026-10-01", "5")], NOW)["items"][0]
    assert stale["quality"] == stale["freshness"] == "STALE"


@pytest.mark.parametrize(
    ("unit", "label"),
    [("percent", "%p"), ("index", "포인트"), ("krw_per_gram", "원/g")],
)
def test_market_changes_preserve_units_and_allow_only_known_weekend_gaps(unit, label):
    metadata = dict(CATALOG["DFF"], unit=unit, calendar="business")
    monday = observed("2026-11-09", "1200.25")
    friday = observed("2026-11-06", "1200")
    with patch.dict(CATALOG, {"DFF": metadata}):
        item = _overview([monday, friday], NOW)["items"][0]
        assert item["change"] == "0.25"
        assert item["change_unit"] == label
        # Missing weekday data remains unknown without a verified holiday calendar.
        thursday = observed("2026-11-05", "1200")
        assert _overview([monday, thursday], NOW)["items"][0]["change"] is None
        missing = observed("2026-11-06", None, "MISSING")
        assert _overview([monday, missing, thursday], NOW)["items"][0]["change"] is None
    assert display_unit(metadata, difference=True) == label
    # Quote snapshots use calendar dates and do not assert a Friday-to-Monday return.
    with patch.dict(CATALOG, {"DFF": dict(metadata, calendar="calendar")}):
        assert _overview([monday, friday], NOW)["items"][0]["change"] is None


def test_export_formats_preserve_unicode_metadata_and_block_formula_interpretation():
    payload = {
        "report_id": 1,
        "rows": [
            {
                "section": "보고서",
                "label": "기준시각",
                "value": "2026-11-10T09:00:00+09:00",
            },
            *[
                {"section": "지표", "label": "value", "value": value}
                for value in ("=1+1", " +CMD", "\t-1+2", "\r@SUM(A1)", "3.8800", "원문")
            ],
        ],
    }
    assert json.loads(export_json(payload)) == payload
    cells = list(csv.reader(io.StringIO(export_csv(payload).decode("utf-8-sig"))))
    assert cells[1][2] == payload["rows"][0]["value"]
    assert all(row[2].startswith("'") for row in cells[2:6])
    assert cells[6][2] == "3.8800"
    data = export_xlsx(payload)
    assert data == export_xlsx(payload)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert archive.testzip() is None
        for name in archive.namelist():
            fromstring(archive.read(name))
        sheet = fromstring(archive.read("xl/worksheets/sheet1.xml"))
        ns = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        assert not sheet.findall(".//x:f", ns)
        values = [node.text for node in sheet.findall(".//x:t", ns)]
        assert "=1+1" in values and "원문" in values


@pytest.mark.parametrize(
    ("unit", "label"), [("index", "포인트"), ("krw_per_gram", "원/g")]
)
def test_price_report_export_never_labels_change_as_percentage_points(unit, label):
    indicator = dict(CATALOG["DFF"], unit=unit)
    report = {
        "report_id": 1,
        "created_at": NOW.isoformat(),
        "as_of": NOW.isoformat(),
        "as_of_kst": NOW.isoformat(),
        "algorithm_version": "market-daily-v3",
        "parameters": {},
        "validation_status": "EXPERIMENTAL",
        "snapshot": {
            "overview": {
                "items": [
                    {
                        "indicator": indicator,
                        "latest": observed("2026-11-09", "1200"),
                        "previous": observed("2026-11-06", "1199"),
                        "quality": "PROVISIONAL",
                        "freshness": "CURRENT",
                        "change": "1",
                    }
                ]
            },
            "risks": {
                "evaluated_at": NOW.isoformat(),
                "last_saved_run_id": None,
                "evaluations": [],
            },
            "analysis": None,
            "backtest": None,
        },
    }
    report["rows"] = report_rows(report)
    assert [row["value"] for row in report["rows"] if row["label"] == "차이 단위"] == [
        label
    ]
    csv_data = export_csv(report).decode("utf-8-sig")
    assert label in csv_data and "%p" not in csv_data
    with zipfile.ZipFile(io.BytesIO(export_xlsx(report))) as archive:
        assert label in archive.read("xl/worksheets/sheet1.xml").decode()


def test_report_rows_put_current_summary_first_and_expand_nested_audit_values():
    report = {
        "report_id": 12,
        "created_at": NOW.isoformat(),
        "as_of": NOW.isoformat(),
        "as_of_kst": "2026-11-10T09:00:00+09:00",
        "algorithm_version": "m6-daily-v1",
        "parameters": {"kind": "daily_overview"},
        "validation_status": "EXPERIMENTAL",
        "snapshot": {
            "overview": {
                "items": [
                    {
                        "indicator": CATALOG["DFF"],
                        "latest": observed("2026-11-09", "3.88"),
                        "previous": None,
                        "quality": "PROVISIONAL",
                        "freshness": "CURRENT",
                        "change": None,
                    }
                ]
            },
            "risks": {
                "evaluated_at": NOW.isoformat(),
                "last_saved_run_id": None,
                "evaluations": [
                    {
                        "label": "미국 금리",
                        "rule_id": "us-dff-level",
                        "version": "1",
                        "status": "NORMAL",
                        "quality": "PROVISIONAL",
                        "reason": "BELOW_THRESHOLD",
                        "validation_status": "EXPERIMENTAL",
                        "parameters": {"thresholds": {"WATCH": 4}},
                        "evidence": {
                            "input_revision_ids": [101, 102],
                            "metric_values": ["3.88"],
                        },
                    }
                ],
            },
            "analysis": None,
            "backtest": {
                "splits": [
                    {
                        "name": "test",
                        "metrics": {"precision": 0.25},
                        "baseline": {"precision": None},
                    }
                ]
            },
        },
    }
    original = json.dumps(report, sort_keys=True)
    rows = report_rows(report)
    assert rows[0]["section"] == "핵심 현황"
    assert "3.88" in rows[0]["value"] and "PROVISIONAL" in rows[0]["value"]
    assert rows[1]["section"] == "핵심 위험 판정" and "NORMAL" in rows[1]["value"]
    assert any(
        row["label"] == "입력 근거 · 입력 수정본 ID [2]" and row["value"] == "102"
        for row in rows
    )
    assert any(
        row["section"] == "최근 백테스트 · 테스트"
        and row["label"] == "선택 규칙 · 정밀도"
        and row["value"] == "0.25"
        for row in rows
    )
    assert all(not row["value"].startswith(("{", "[")) for row in rows)
    assert json.dumps(report, sort_keys=True) == original


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("POST", URL, {"kind": "secret"}),
        ("POST", URL, {"as_of": "2999-01-01"}),
        ("GET", URL + "?limit=101", None),
        ("GET", URL + "?offset=-1", None),
        ("GET", URL + "/0", None),
        ("GET", URL + "/1/export/html", None),
    ],
)
def test_invalid_report_inputs_do_not_touch_database(method, path, body):
    with patch("abc_api.reports.database") as database:
        assert call(method, path, body).status_code == 422
    database.assert_not_called()


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", URL),
        ("GET", URL),
        ("GET", URL + "/1"),
        ("GET", URL + "/1/export/csv"),
    ],
)
def test_unavailable_report_store_exposes_only_generic_message(method, path):
    with patch(
        "abc_api.reports.database", side_effect=psycopg.OperationalError("secret")
    ):
        response = call(method, path)
    assert response.status_code == 503 and "secret" not in response.text
