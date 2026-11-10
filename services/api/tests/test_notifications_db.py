import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import httpx
import psycopg
import pytest
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from abc_api.ingest import ingest
from abc_api.main import app
from abc_api.notifications import Settings, eligible, queue, tick
from abc_api.telegram_transport import DeliveryError

pytestmark = pytest.mark.skipif(
    os.getenv("ABC_TEST_DB") != "1", reason="requires isolated PostgreSQL"
)
NOW = datetime(2026, 1, 5, 23, tzinfo=timezone.utc)
CONFIG = Settings(True, "private-secret", "123")


class FakeTelegram:
    def __init__(self, failures=()):
        self.sent = []
        self.failures = list(failures)
        self.messages = [
            {
                "update_id": 1,
                "message": {"chat": {"id": 123, "type": "private"}, "text": "/start"},
            }
        ]

    def updates(self, offset):
        return [item for item in self.messages if item["update_id"] >= offset]

    def send(self, chat, text):
        self.sent.append((chat, text))
        if self.failures:
            raise self.failures.pop(0)
        return 42


@pytest.fixture(autouse=True)
def clean_database():
    with psycopg.connect() as conn:
        conn.execute(
            "TRUNCATE notification_attempts,notification_deliveries,notification_state,reports,risk_evaluations,risk_events,risk_runs,risk_rules,observations,source_fetch_runs,indicators RESTART IDENTITY CASCADE"
        )


def deliveries():
    with psycopg.connect(row_factory=dict_row) as conn:
        return conn.execute(
            "SELECT * FROM notification_deliveries ORDER BY id"
        ).fetchall()


def test_enrollment_allowlist_daily_idempotency_and_concurrent_ticks():
    transport = FakeTelegram()
    transport.messages[0]["message"]["chat"]["id"] = 456
    tick(NOW, transport, CONFIG)
    assert not deliveries() and not transport.sent
    transport.messages = [
        {
            "update_id": 2,
            "message": {"chat": {"id": 123, "type": "group"}, "text": "/start"},
        }
    ]
    tick(NOW, transport, CONFIG)
    assert not deliveries()
    transport.messages = [
        {
            "update_id": 3,
            "message": {"chat": {"id": 123, "type": "private"}, "text": "/start abc"},
        }
    ]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: tick(NOW, transport, CONFIG), range(4)))
    assert len(transport.sent) == 1 and deliveries()[0]["status"] == "SENT"
    tick(NOW + timedelta(hours=1), transport, CONFIG)
    assert len(deliveries()) == 1 and len(transport.sent) == 1
    tick(NOW + timedelta(days=1), transport, CONFIG)
    assert len(deliveries()) == 2 and len(transport.sent) == 2


def test_retry_rate_limit_uncertain_and_recipient_change():
    transport = FakeTelegram([DeliveryError("TELEGRAM_HTTP_429", retry_after=120)])
    tick(NOW, transport, CONFIG)
    assert deliveries()[0]["status"] == "RETRY"
    tick(NOW + timedelta(seconds=60), transport, CONFIG)
    assert len(transport.sent) == 1
    transport.failures = [DeliveryError("TRANSPORT_UNCERTAIN", uncertain=True)]
    tick(NOW + timedelta(seconds=121), transport, CONFIG)
    assert deliveries()[0]["status"] == "UNKNOWN"
    tick(NOW + timedelta(minutes=5), transport, CONFIG)
    assert len(transport.sent) == 2
    with psycopg.connect() as conn:
        conn.execute("UPDATE notification_deliveries SET status='RETRY'")
    tick(NOW + timedelta(minutes=6), transport, Settings(True, "another-secret", "123"))
    # Existing /start updates are tied to the previous bot token only via enrollment reset.
    assert deliveries()[0]["status"] == "CANCELLED"


def test_restart_during_send_keeps_delivery_and_attempt_unknown():
    transport = FakeTelegram()
    tick(NOW, transport, CONFIG)
    with psycopg.connect() as conn:
        conn.execute("UPDATE notification_deliveries SET status='SENDING'")
        conn.execute("UPDATE notification_attempts SET status='SENDING'")
    tick(NOW + timedelta(minutes=1), transport, CONFIG)
    assert deliveries()[0]["status"] == "UNKNOWN" and len(transport.sent) == 1
    with psycopg.connect() as conn:
        assert (
            conn.execute("SELECT status FROM notification_attempts").fetchone()[0]
            == "UNKNOWN"
        )


def test_global_rate_limit_blocks_other_ready_messages_and_retries_are_bounded():
    transport = FakeTelegram([DeliveryError("TELEGRAM_HTTP_429", retry_after=120)])
    tick(NOW, transport, CONFIG)
    with psycopg.connect() as conn:
        queue(conn, CONFIG, "second", "DAILY", "another brief", NOW)
    tick(NOW + timedelta(seconds=60), transport, CONFIG)
    assert len(transport.sent) == 1
    with psycopg.connect() as conn:
        conn.execute("DELETE FROM notification_deliveries WHERE dedupe_key='second'")
    transport.failures = [DeliveryError("TELEGRAM_HTTP_500", retry_after=60)] * 5
    for minute in (3, 6, 12, 24, 48):
        tick(NOW + timedelta(minutes=minute), transport, CONFIG)
    assert deliveries()[0]["attempts"] == 5
    assert deliveries()[0]["status"] == "FAILED"


def seed_eligible():
    ingest(
        "DFF",
        lambda _: "observation_date,DFF\n2026-01-03,5\n2026-01-04,5\n2026-01-05,5",
    )
    with psycopg.connect(row_factory=dict_row) as conn:
        conn.execute(
            "UPDATE observations SET quality='VALIDATED',available_at='2026-01-05T00:00:00Z'"
        )
        ids = [row["id"] for row in conn.execute("SELECT id FROM observations")]
    result = {
        "status": "WARNING",
        "validation_status": "VALIDATED",
        "urgent_alert_eligible": True,
        "quality": "VALIDATED",
        "evidence": {"input_revision_ids": ids},
    }
    return {"evaluated_at": NOW, "result": result}


def test_urgent_gate_rejects_experimental_and_new_missing_observation():
    row = seed_eligible()
    with psycopg.connect(row_factory=dict_row) as conn:
        assert eligible(conn, row, NOW)
        row["result"]["validation_status"] = "EXPERIMENTAL"
        assert not eligible(conn, row, NOW)
        row["result"]["validation_status"] = "VALIDATED"
        assert not eligible(conn, row, NOW + timedelta(hours=1))
    ingest(
        "DFF",
        lambda _: (
            "observation_date,DFF\n2026-01-03,5\n2026-01-04,5\n2026-01-05,5\n2026-01-06,."
        ),
    )
    with psycopg.connect(row_factory=dict_row) as conn:
        conn.execute("UPDATE observations SET available_at='2026-01-05T00:00:00Z'")
        later = NOW + timedelta(hours=2)
        row["evaluated_at"] = later
        assert not eligible(conn, row, later)


def test_status_contains_no_token_chat_id_or_message_bodies():
    tick(NOW, FakeTelegram(), CONFIG)

    async def get():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            return await client.get("/api/v1/notifications")

    with patch("abc_api.notifications.settings", return_value=CONFIG):
        response = asyncio.run(get())
    assert response.status_code == 200 and response.json()["enrolled"]
    assert (
        "private-secret" not in response.text
        and "chat_id" not in response.text
        and "body" not in response.text
    )


def test_urgent_lifecycle_escalation_cooldown_unknown_and_resolution():
    candidate = seed_eligible()
    result = candidate["result"] | {"label": "Approved fixture", "reason": "fixture"}
    with psycopg.connect() as conn:
        conn.execute(
            "INSERT INTO risk_rules(rule_id,version,definition) VALUES ('fixture','1','{}')"
        )
        event = conn.execute(
            """INSERT INTO risk_events(rule_id,version,status,peak_status,opened_at,last_seen_at)
            VALUES ('fixture','1','WARNING','WARNING',%s,%s) RETURNING id""",
            (NOW, NOW),
        ).fetchone()[0]

    def evaluation(at, status, closed=False):
        with psycopg.connect() as conn:
            run = conn.execute(
                "INSERT INTO risk_runs(evaluated_at) VALUES (%s) RETURNING id", (at,)
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO risk_evaluations(run_id,rule_id,version,position,result,event_id,action) VALUES (%s,'fixture','1',0,%s,%s,'MAINTAINED')",
                (run, Jsonb(result | {"status": status}), event),
            )
            if closed:
                conn.execute(
                    "UPDATE risk_events SET closed_at=%s WHERE id=%s", (at, event)
                )

    config = Settings(True, "private-secret", "123", daily_time="23:59")
    transport = FakeTelegram()
    evaluation(NOW, "WARNING")
    tick(NOW, transport, config)
    tick(NOW + timedelta(seconds=2), transport, config)
    assert len(transport.sent) == 1 and len(deliveries()) == 1
    evaluation(NOW + timedelta(seconds=10), "CRITICAL")
    tick(NOW + timedelta(seconds=10), transport, config)
    assert len(transport.sent) == 1 and deliveries()[1]["status"] == "PENDING"
    evaluation(NOW + timedelta(seconds=20), "UNKNOWN")
    tick(NOW + timedelta(seconds=20), transport, config)
    assert deliveries()[1]["status"] == "CANCELLED"
    evaluation(NOW + timedelta(hours=1, seconds=1), "CRITICAL")
    tick(NOW + timedelta(hours=1, seconds=1), transport, config)
    assert len(transport.sent) == 2 and deliveries()[1]["status"] == "SENT"
    with psycopg.connect() as conn:
        conn.execute(
            "UPDATE notification_deliveries SET status='RETRY',next_attempt_at=%s WHERE severity='CRITICAL'",
            (NOW,),
        )
    evaluation(NOW + timedelta(hours=1, seconds=2), "NORMAL", closed=True)
    tick(NOW + timedelta(hours=1, seconds=2), transport, config)
    assert len(transport.sent) == 2 and deliveries()[1]["status"] == "CANCELLED"
