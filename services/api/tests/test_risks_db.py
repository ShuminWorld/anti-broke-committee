"""Exercise transactional event state, evidence and concurrent evaluations."""

import asyncio
import os
from datetime import date, datetime, timezone
from unittest.mock import patch

import httpx
import psycopg
import pytest
from psycopg.rows import dict_row

from abc_api.ingest import ingest
from abc_api.main import app
from abc_api.risk_engine import RULES
from abc_api.risks import observe

pytestmark = pytest.mark.skipif(
    os.getenv("ABC_TEST_DB") != "1", reason="requires isolated PostgreSQL"
)
URL = "/api/v1/risks"


@pytest.fixture(autouse=True)
def clean_database():
    with psycopg.connect() as conn:
        conn.execute(
            "TRUNCATE risk_evaluations,risk_events,risk_runs,risk_rules,"
            "observations,source_fetch_runs,indicators RESTART IDENTITY CASCADE"
        )


async def request(method="POST"):
    path = URL if method == "GET" else URL + "/evaluate"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        return await client.request(method, path)


def run(method="POST"):
    response = asyncio.run(request(method))
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def fixture_evaluation(level):
    rule = RULES[0]
    return {
        **{k: rule[k] for k in ("rule_id", "version", "kind", "label", "domain")},
        "status": level,
        "quality": "MISSING" if level == "UNKNOWN" else "PROVISIONAL",
        "reason": "fixture",
        "parameters": rule["parameters"],
        "evidence": {"input_revision_ids": []},
        "validation_status": "EXPERIMENTAL",
        "urgent_alert_eligible": False,
    }


def test_empty_monitor_then_real_engine_with_no_observations():
    assert run("GET") == {"evaluated_at": None, "evaluations": [], "events": []}
    result = run()
    assert result == run("GET")
    assert result["events"] == []
    evaluations = result["evaluations"]
    assert len(evaluations) == len(RULES)
    assert all(e["status"] == "UNKNOWN" for e in evaluations)
    assert all(e["validation_status"] == "EXPERIMENTAL" for e in evaluations)
    assert all(e["urgent_alert_eligible"] is False for e in evaluations)


def test_open_maintain_unknown_change_resolve_and_reopen():
    levels = [
        "WATCH",
        "WATCH",
        "UNKNOWN",
        "CRITICAL",
        "WARNING",
        "NORMAL",
        "NORMAL",
        "WATCH",
    ]
    outcomes = [[fixture_evaluation(level)] for level in levels]
    with patch("abc_api.risks.evaluate_rules", side_effect=outcomes):
        results = [run() for _ in levels]
    opened, maintained, unknown, peak, lower, closed, repeated, reopened = results
    event = opened["events"][0]
    assert maintained["events"][0]["last_seen_at"] == maintained["evaluated_at"]
    assert unknown["events"] == maintained["events"]
    assert peak["events"][0]["status"] == "CRITICAL"
    assert lower["events"][0]["peak_status"] == "CRITICAL"
    assert closed["events"][0]["closed_at"] == closed["evaluated_at"]
    assert repeated["events"] == closed["events"]
    assert len(reopened["events"]) == 2
    assert reopened["events"][0]["id"] != event["id"]
    assert [t["action"] for t in closed["events"][0]["transitions"]] == [
        "OPENED",
        "ESCALATED",
        "DEESCALATED",
        "RESOLVED",
    ]
    assert run("GET") == reopened
    with psycopg.connect() as conn:
        actions = conn.execute(
            "SELECT action FROM risk_evaluations ORDER BY run_id"
        ).fetchall()
        assert [action for (action,) in actions] == [
            "OPENED",
            "MAINTAINED",
            "UNKNOWN",
            "ESCALATED",
            "DEESCALATED",
            "RESOLVED",
            "NORMAL",
            "OPENED",
        ]


def test_concurrent_clients_share_one_active_event():
    async def simultaneous():
        return await asyncio.gather(*(request() for _ in range(4)))

    with patch(
        "abc_api.risks.evaluate_rules", return_value=[fixture_evaluation("WATCH")]
    ):
        responses = asyncio.run(simultaneous())
    assert all(response.status_code == 200 for response in responses)
    assert len({response.json()["events"][0]["id"] for response in responses}) == 1
    with psycopg.connect() as conn:
        actions = conn.execute(
            "SELECT action,count(*) FROM risk_evaluations GROUP BY action"
        ).fetchall()
    assert dict(actions) == {"OPENED": 1, "MAINTAINED": 3}


def test_write_failure_rolls_back_rule_run_and_event():
    with psycopg.connect() as conn:
        conn.execute(
            "ALTER TABLE risk_evaluations ADD CONSTRAINT inject_failure "
            "CHECK (action <> 'OPENED')"
        )
    try:
        with patch(
            "abc_api.risks.evaluate_rules", return_value=[fixture_evaluation("WATCH")]
        ):
            assert asyncio.run(request()).status_code == 503
        assert run("GET") == {"evaluated_at": None, "evaluations": [], "events": []}
        with psycopg.connect() as conn:
            assert conn.execute("SELECT count(*) FROM risk_rules").fetchone()[0] == 0
            assert conn.execute("SELECT count(*) FROM risk_events").fetchone()[0] == 0
    finally:
        with psycopg.connect() as conn:
            conn.execute("ALTER TABLE risk_evaluations DROP CONSTRAINT inject_failure")


def test_same_rule_version_cannot_change_its_definition():
    saved = run()
    with patch("abc_api.risks.RULES", [RULES[0] | {"label": "modified"}]):
        assert asyncio.run(request()).status_code == 409
    assert run("GET") == saved


def test_observation_snapshot_uses_latest_eligible_revision_including_missing():
    day = date(2000, 1, 1)
    for value in ("1", ".", "3"):
        ingest("DFF", lambda _, v=value: f"observation_date,DFF\n{day},{v}")
    with psycopg.connect(row_factory=dict_row) as conn:
        conn.execute(
            """UPDATE observations SET available_at='2000-01-01'::timestamptz
               + id * interval '1 day', release_at=CASE WHEN value=3
               THEN '2001-01-01'::timestamptz END"""
        )
        rows = observe(conn, datetime(2000, 1, 5, tzinfo=timezone.utc))["DFF"]
    assert len(rows) == 1 and rows[0]["quality"] == "MISSING"
