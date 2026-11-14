"""Run only via test-m8-pilot.sh with a new ephemeral database."""

import runpy
from datetime import datetime, time, timedelta
from pathlib import Path

from abc_api.ingest import ingest
from abc_api.reports import create_report, database

pilot = runpy.run_path(str(Path(__file__).with_name("pilot-status.py")))


def main():
    import psycopg

    with psycopg.connect() as conn:
        assert pilot["status"](conn)["phase"] == "AWAITING_FIVE_ECONOMY_REPORT"
        for code in pilot["SERIES"]:
            ingest(code, lambda s: f"observation_date,{s}\n2020-01-01,1.25\n")
        now = datetime.now(pilot["KST"])
        with database() as writer:
            report = create_report(writer, now)
        baseline = pilot["status"](conn)
        assert baseline["phase"] == "OBSERVING" and baseline["completed_days"] == 0
        assert baseline["baseline_report_id"] == report["report_id"]
        start = datetime.combine(now.date(), time.min, tzinfo=now.tzinfo)
        end = start + timedelta(days=1)
        day = pilot["evaluate_day"](conn, start, end)
        assert (
            "DAILY_DELIVERY_MISSING" in day["issues"]
            and "NO_RISK_EVALUATION" in day["issues"]
        )
        scheduled_key = "daily:" + now.date().isoformat()
        assert "DAILY_REPORT_MISSING" in day["issues"]
        with database() as writer:
            scheduled = create_report(writer, now, idempotency_key=scheduled_key)
        delivery_id = conn.execute(
            """INSERT INTO notification_deliveries
               (identity,dedupe_key,kind,report_id,body,status,created_at,next_attempt_at,sent_at)
               VALUES('fixture',%s,'DAILY',%s,'fixture','SENT',%s,%s,%s) RETURNING id""",
            (scheduled_key, scheduled["report_id"], now, now, now),
        ).fetchone()[0]
        conn.execute(
            """INSERT INTO notification_attempts(delivery_id,attempted_at,status,error_code)
               VALUES (%s,%s,'RETRY','TELEGRAM_HTTP_429')""",
            (delivery_id, now),
        )
        day = pilot["evaluate_day"](conn, start, end)
        assert day["report_ids"] == [scheduled["report_id"]]
        assert day["daily_report_created"] and day["failed_notification_attempts"] == {
            "RETRY": 1
        }
        assert (
            day["deliveries_by_day_end"] == 1 and "REPORT_DATA_QUALITY" in day["issues"]
        )
        assert all(quality == "STALE" for quality in day["report_quality"].values())
    print("M8 pilot evidence checks passed")


if __name__ == "__main__":
    main()
