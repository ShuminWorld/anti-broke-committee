"""Evaluate the M8 pilot from committed evidence in the ABC database."""

import json
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import psycopg
from abc_api.catalog import CATALOG
from abc_api.collection_schedule import INTERVAL

KST = ZoneInfo("Asia/Seoul")
DAYS = 14
SERIES = {
    "DFF": "US",
    "IRSTCI01KRM156N": "KR",
    "IRSTCI01JPM156N": "JP",
    "IR3TIB01CNM156N": "CN",
    "ECBDFR": "EA",
}


def baseline(conn):
    # Require five observed series and their retained source evidence. A stale
    # observation is still an observation; its age is recorded separately.
    return conn.execute(
        """
        SELECT r.id,r.created_at
        FROM reports r
        WHERE (
          SELECT count(DISTINCT item->'indicator'->>'id')
          FROM jsonb_array_elements(r.document #> '{snapshot,overview,items}') AS item
          JOIN observations o ON o.id=(item->'latest'->>'revision_id')::bigint
            AND o.indicator_id=item->'indicator'->>'id'
          JOIN source_fetch_runs f ON f.id=o.fetch_run_id AND f.status='SUCCEEDED'
          WHERE item->'indicator'->>'id'=ANY(%s) AND o.value IS NOT NULL
            AND item->'latest'->>'value' IS NOT NULL
            AND item->>'quality' IN ('PROVISIONAL','VALIDATED','STALE')
        )=%s ORDER BY r.created_at,r.id LIMIT 1
        """,
        (list(SERIES), len(SERIES)),
    ).fetchone()


def evaluate_day(conn, start, end):
    late_sources = []
    failed_fetches = {}
    for code in SERIES:
        last_success, failures = conn.execute(
            """SELECT max(retrieved_at) FILTER (WHERE status='SUCCEEDED'),
               count(*) FILTER (WHERE status='FAILED' AND retrieved_at >= %s)
               FROM source_fetch_runs WHERE indicator_id=%s AND retrieved_at < %s""",
            (start, code, end),
        ).fetchone()
        # Three minutes allow one polling cycle and a bounded source request.
        age_limit = INTERVAL[CATALOG[code]["frequency"]] + timedelta(minutes=3)
        if last_success is None or end - last_success > age_limit:
            late_sources.append(code)
        if failures:
            failed_fetches[code] = failures
    risk_runs = conn.execute(
        "SELECT count(*) FROM risk_runs WHERE evaluated_at >= %s AND evaluated_at < %s",
        (start, end),
    ).fetchone()[0]
    day = start.date().isoformat()
    deliveries = conn.execute(
        """SELECT n.status,n.sent_at,r.id,r.document #> '{snapshot,overview,items}'
           FROM notification_deliveries n LEFT JOIN reports r ON r.id=n.report_id
           WHERE n.kind='DAILY' AND n.dedupe_key=%s AND n.created_at >= %s
             AND n.created_at < %s ORDER BY n.id""",
        ("daily:" + day, start, end),
    ).fetchall()
    timely = [
        row
        for row in deliveries
        if row[0] == "SENT" and row[1] is not None and row[1] < end
    ]
    attempts = dict(
        conn.execute(
            """SELECT status,count(*) FROM notification_attempts
           WHERE attempted_at >= %s AND attempted_at < %s
           AND status IN ('RETRY','FAILED','UNKNOWN') GROUP BY status""",
            (start, end),
        ).fetchall()
    )
    report_exists = conn.execute(
        """SELECT EXISTS(SELECT FROM reports WHERE idempotency_key=%s
           AND created_at >= %s AND created_at < %s)""",
        ("daily:" + day, start, end),
    ).fetchone()[0]
    indicators = {
        item["indicator"]["id"]: item for row in timely for item in row[3] or []
    }
    quality = {
        code: indicators.get(code, {}).get("quality", "MISSING") for code in SERIES
    }
    report_issues = [
        code
        for code, value in quality.items()
        if value not in {"PROVISIONAL", "VALIDATED"}
    ]
    issues = []
    if late_sources:
        issues.append("COLLECTION_OVERDUE")
    if failed_fetches:
        issues.append("SOURCE_FAILURE")
    if not risk_runs:
        issues.append("NO_RISK_EVALUATION")
    if not report_exists:
        issues.append("DAILY_REPORT_MISSING")
    if attempts:
        issues.append("NOTIFICATION_ATTEMPT_FAILURE")
    if len(timely) != 1:
        issues.append(
            "DAILY_DELIVERY_MISSING" if not timely else "DUPLICATE_DAILY_DELIVERY"
        )
    if timely and report_issues:
        issues.append("REPORT_DATA_QUALITY")
    return {
        "date": day,
        "overdue_sources": late_sources,
        "failed_fetches": failed_fetches,
        "risk_evaluations": risk_runs,
        "daily_report_created": report_exists,
        "failed_notification_attempts": attempts,
        "deliveries_by_day_end": len(timely),
        "report_ids": [row[2] for row in timely],
        "report_quality": quality,
        "issues": issues,
    }


def status(conn):
    anchor = baseline(conn)
    now = conn.execute("SELECT CURRENT_TIMESTAMP").fetchone()[0].astimezone(KST)
    if not anchor:
        return {
            "phase": "AWAITING_FIVE_ECONOMY_REPORT",
            "checked_at": now.isoformat(),
            "completed_days": 0,
            "target_days": DAYS,
        }
    first_day = anchor[1].astimezone(KST).date() + timedelta(days=1)
    completed = min(DAYS, max(0, (now.date() - first_day).days))
    days = []
    for offset in range(completed):
        start = datetime.combine(
            first_day + timedelta(days=offset), time.min, tzinfo=KST
        )
        days.append(evaluate_day(conn, start, start + timedelta(days=1)))
    return {
        "phase": "REVIEW_DUE" if completed == DAYS else "OBSERVING",
        "checked_at": now.isoformat(),
        "baseline_report_id": anchor[0],
        "baseline_created_at": anchor[1].astimezone(KST).isoformat(),
        "first_full_day_kst": first_day.isoformat(),
        "review_from_kst": (first_day + timedelta(days=DAYS)).isoformat(),
        "completed_days": completed,
        "target_days": DAYS,
        "days_with_issues": sum(bool(day["issues"]) for day in days),
        "days": days,
    }


if __name__ == "__main__":
    with psycopg.connect(
        connect_timeout=5, options="-c statement_timeout=15000"
    ) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        print(json.dumps(status(conn), indent=2, ensure_ascii=False))
