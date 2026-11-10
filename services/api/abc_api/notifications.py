"""Single-recipient Telegram outbox. Network work is serialized by a session lock."""

import hashlib
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Annotated
from zoneinfo import ZoneInfo

import psycopg
from fastapi import APIRouter, HTTPException, Query, Response
from psycopg.rows import dict_row

from abc_api.catalog import CATALOG
from abc_api.telegram_transport import DeliveryError, Telegram

router = APIRouter(prefix="/api/v1/notifications")
KST = ZoneInfo("Asia/Seoul")
LOCK = "abc.telegram.worker"


@dataclass(frozen=True)
class Settings:
    enabled: bool
    token: str = field(repr=False)
    chat_id: str = field(repr=False)
    daily_time: str = "07:30"
    dashboard_url: str = "http://localhost:3000"
    cooldown_seconds: int = 3600
    max_age_seconds: int = 900

    @property
    def configured(self):
        return bool(self.token and re.fullmatch(r"[1-9][0-9]*", self.chat_id))

    @property
    def identity(self):
        return hashlib.sha256((self.token + ":" + self.chat_id).encode()).hexdigest()


def settings():
    schedule = os.getenv("TELEGRAM_DAILY_TIME", "07:30")
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", schedule):
        raise ValueError("INVALID_DAILY_TIME")
    return Settings(
        os.getenv("TELEGRAM_ENABLED", "false").lower() == "true",
        os.getenv("TELEGRAM_BOT_TOKEN", ""),
        os.getenv("TELEGRAM_ALLOWED_CHAT_ID", ""),
        schedule,
        os.getenv("ABC_DASHBOARD_URL", "http://localhost:3000"),
        max(1, int(os.getenv("TELEGRAM_RISK_COOLDOWN_SECONDS", "3600"))),
        max(1, int(os.getenv("TELEGRAM_RISK_MAX_AGE_SECONDS", "900"))),
    )


def database():
    return psycopg.connect(
        row_factory=dict_row,
        connect_timeout=3,
        options="-c statement_timeout=10000 -c lock_timeout=5000 -c timezone=UTC",
    )


def enroll(conn, config, transport, now):
    state = conn.execute("SELECT * FROM notification_state WHERE id=true").fetchone()
    if state is None or state["identity"] != config.identity:
        conn.execute(
            "UPDATE notification_deliveries SET status='CANCELLED',error_code='RECIPIENT_CHANGED' WHERE status IN ('PENDING','RETRY')"
        )
        conn.execute(
            """INSERT INTO notification_state(id,identity) VALUES (true,%s)
            ON CONFLICT(id) DO UPDATE SET identity=excluded.identity,update_offset=0,
            enrolled=false,last_error=NULL""",
            (config.identity,),
        )
        conn.commit()
        state = {"update_offset": 0, "enrolled": False}
    updates = [] if state["enrolled"] else transport.updates(state["update_offset"])
    offset = state["update_offset"]
    enrolled = state["enrolled"]
    for update in updates:
        offset = max(offset, int(update["update_id"]) + 1)
        message = update.get("message", {})
        chat = message.get("chat", {})
        text = message.get("text", "").split()
        if (
            chat.get("type") == "private"
            and str(chat.get("id")) == config.chat_id
            and text
            and text[0].split("@")[0] == "/start"
        ):
            enrolled = True
    conn.execute(
        """UPDATE notification_state SET update_offset=%s,enrolled=%s,
        last_checked_at=%s,last_error=NULL WHERE id=true""",
        (offset, enrolled, now),
    )
    conn.commit()
    return enrolled


def daily_text(report, config):
    lines = ["파산방지위원회 BOT", "일일 브리핑 · " + report["as_of_kst"], ""]
    for item in report["snapshot"]["overview"]["items"]:
        indicator, latest = item["indicator"], item.get("latest")
        value = (
            latest.get("value")
            if latest and item["quality"] in {"VALIDATED", "PROVISIONAL"}
            else None
        )
        lines.append(f"{indicator['country']} · {indicator['name']}")
        change = item.get("change") if value is not None else None
        lines.append(
            f"값 {str(value) + '%' if value is not None else '판정 불가'} · 변화 {str(change) + '%p' if change is not None else '—'} · {item['quality']}"
        )
        if latest:
            lines.append("관측 " + str(latest["observation_date"]))
        lines.append(indicator["source_url"])
    lines.append("")
    for risk in report["snapshot"]["risks"]["evaluations"]:
        lines.append(
            f"{risk['label']} · {risk['status']} · {risk['validation_status']}"
        )
        lines.append(f"입력 {risk['quality']} · 근거 {risk['reason']}")
    lines.append(
        f"보고서 #{report['report_id']} · {config.dashboard_url.rstrip('/')}/reports"
    )
    text = "\n".join(lines)
    if len(text) > 4000:
        raise ValueError("REPORT_TOO_LONG")
    return text


def queue(
    conn, config, key, kind, body, now, report_id=None, event_id=None, severity=None
):
    conn.execute(
        """INSERT INTO notification_deliveries
        (identity,dedupe_key,kind,body,created_at,next_attempt_at,report_id,event_id,severity)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(identity,dedupe_key)
        DO UPDATE SET status='PENDING',error_code=NULL,body=excluded.body,
            next_attempt_at=excluded.next_attempt_at
        WHERE notification_deliveries.status='CANCELLED'""",
        (config.identity, key, kind, body, now, now, report_id, event_id, severity),
    )


def urgent_candidates(conn, now, max_age_seconds=900):
    rows = conn.execute("""SELECT e.id AS event_id,v.result,r.evaluated_at
        FROM risk_evaluations v JOIN risk_runs r ON r.id=v.run_id
        JOIN risk_events e ON e.id=v.event_id
        WHERE r.id=(SELECT max(id) FROM risk_runs) AND e.closed_at IS NULL""").fetchall()
    return {
        row["event_id"]: row
        for row in rows
        if eligible(conn, row, now, max_age_seconds)
    }


def eligible(conn, row, now, max_age_seconds=900):
    result = row["result"]
    if (
        result.get("status") not in {"WARNING", "CRITICAL"}
        or result.get("validation_status") != "VALIDATED"
        or result.get("urgent_alert_eligible") is not True
        or result.get("quality") != "VALIDATED"
        or not timedelta(0)
        <= now - row["evaluated_at"]
        <= timedelta(seconds=max_age_seconds)
    ):
        return False
    ids = result.get("evidence", {}).get("input_revision_ids", [])
    if not ids:
        return False
    inputs = conn.execute(
        """SELECT id,indicator_id,observation_date,quality FROM (
        SELECT DISTINCT ON(indicator_id,observation_date) * FROM observations
        WHERE available_at<=%s AND (release_at IS NULL OR release_at<=%s) AND observation_date<=%s
        ORDER BY indicator_id,observation_date,available_at DESC,id DESC) current
        WHERE id=ANY(%s)""",
        (now, now, now.date(), ids),
    ).fetchall()
    if len(inputs) != len(set(ids)) or any(
        item["quality"] != "VALIDATED" or item["indicator_id"] not in CATALOG
        for item in inputs
    ):
        return False
    latest = {}
    for item in inputs:
        code = item["indicator_id"]
        latest[code] = max(
            latest.get(code, item["observation_date"]), item["observation_date"]
        )
    current = conn.execute(
        """SELECT indicator_id,max(observation_date) AS day
        FROM observations WHERE indicator_id=ANY(%s) AND available_at<=%s
        AND (release_at IS NULL OR release_at<=%s) AND observation_date<=%s
        GROUP BY indicator_id""",
        (list(latest), now, now, now.date()),
    ).fetchall()
    return all(
        item["day"] == latest[item["indicator_id"]]
        and 0
        <= (now.date() - item["day"]).days
        <= CATALOG[item["indicator_id"]]["stale_after_days"]
        for item in current
    )


def schedule(conn, config, now):
    from abc_api.reports import create_report

    local = now.astimezone(KST)
    if local.strftime("%H:%M") >= config.daily_time:
        key = "daily:" + local.date().isoformat()
        exists = conn.execute(
            "SELECT 1 FROM notification_deliveries WHERE identity=%s AND dedupe_key=%s",
            (config.identity, key),
        ).fetchone()
        if not exists:
            report = create_report(conn, now, idempotency_key=key)
            queue(
                conn,
                config,
                key,
                "DAILY",
                daily_text(report, config),
                now,
                report_id=report["report_id"],
            )
    candidates = urgent_candidates(conn, now, config.max_age_seconds)
    for event_id, row in candidates.items():
        result = row["result"]
        body = f"파산방지위원회 BOT\n{result['label']} · {result['status']}\n근거 {result['reason']}\n{config.dashboard_url.rstrip('/')}/risks"
        queue(
            conn,
            config,
            f"risk:{event_id}:{result['status']}",
            "RISK",
            body,
            now,
            event_id=event_id,
            severity=result["status"],
        )
    conn.commit()
    return candidates


def deliver(conn, config, transport, now, candidates):
    # A committed SENDING row has unknown remote outcome after process interruption.
    conn.execute(
        "UPDATE notification_deliveries SET status='UNKNOWN',error_code='INTERRUPTED_SEND' WHERE status='SENDING'"
    )
    conn.execute(
        "UPDATE notification_attempts SET status='UNKNOWN',error_code='INTERRUPTED_SEND' WHERE status='SENDING'"
    )
    rows = conn.execute(
        """SELECT * FROM notification_deliveries WHERE identity=%s
        AND status IN ('PENDING','RETRY') ORDER BY id""",
        (config.identity,),
    ).fetchall()
    for row in rows:
        expired = (
            row["kind"] == "DAILY"
            and row["created_at"].astimezone(KST).date() != now.astimezone(KST).date()
        )
        invalid = row["kind"] == "RISK" and (
            row["event_id"] not in candidates
            or candidates[row["event_id"]]["result"]["status"] != row["severity"]
        )
        if expired or invalid:
            conn.execute(
                "UPDATE notification_deliveries SET status='CANCELLED',error_code='STALE_OR_INELIGIBLE' WHERE id=%s",
                (row["id"],),
            )
    conn.commit()
    # Respect a rate-limit response across the entire recipient queue.
    blocked = conn.execute(
        """SELECT 1 FROM notification_deliveries WHERE identity=%s
        AND ((error_code='TELEGRAM_HTTP_429' AND next_attempt_at>%s)
          OR attempted_at>%s) LIMIT 1""",
        (config.identity, now, now - timedelta(seconds=1)),
    ).fetchone()
    if blocked:
        return
    row = conn.execute(
        """SELECT * FROM notification_deliveries WHERE identity=%s
        AND status IN ('PENDING','RETRY') AND next_attempt_at<=%s ORDER BY id LIMIT 1""",
        (config.identity, now),
    ).fetchone()
    if row is None:
        return
    if row["kind"] == "RISK":
        previous = conn.execute(
            "SELECT max(attempted_at) AS last FROM notification_deliveries WHERE identity=%s AND event_id=%s AND id<>%s AND status IN ('SENT','UNKNOWN')",
            (config.identity, row["event_id"], row["id"]),
        ).fetchone()["last"]
        if previous and now - previous < timedelta(seconds=config.cooldown_seconds):
            conn.execute(
                "UPDATE notification_deliveries SET next_attempt_at=%s WHERE id=%s",
                (previous + timedelta(seconds=config.cooldown_seconds), row["id"]),
            )
            conn.commit()
            return
        fresh = urgent_candidates(conn, now, config.max_age_seconds).get(
            row["event_id"]
        )
        if fresh is None or fresh["result"]["status"] != row["severity"]:
            conn.execute(
                "UPDATE notification_deliveries SET status='CANCELLED',error_code='STALE_OR_INELIGIBLE' WHERE id=%s",
                (row["id"],),
            )
            conn.commit()
            return
    conn.execute(
        "UPDATE notification_deliveries SET status='SENDING',attempts=attempts+1,attempted_at=%s WHERE id=%s",
        (now, row["id"]),
    )
    attempt = conn.execute(
        "INSERT INTO notification_attempts(delivery_id,attempted_at,status) VALUES (%s,%s,'SENDING') RETURNING id",
        (row["id"], now),
    ).fetchone()["id"]
    conn.commit()
    try:
        message_id = transport.send(config.chat_id, row["body"])
        state, error, delay = "SENT", None, 0
    except DeliveryError as failure:
        state = "UNKNOWN" if failure.uncertain else "FAILED"
        if failure.retry_after is not None and row["attempts"] < 4:
            state = "RETRY"
        error = failure.code
        delay = max(failure.retry_after or 0, 30 * 2 ** row["attempts"])
        message_id = None
    conn.execute(
        """UPDATE notification_deliveries SET status=%s,error_code=%s,
        next_attempt_at=%s,sent_at=%s,message_id=%s WHERE id=%s""",
        (
            state,
            error,
            now + timedelta(seconds=delay),
            now if state == "SENT" else None,
            message_id,
            row["id"],
        ),
    )
    conn.execute(
        "UPDATE notification_attempts SET status=%s,error_code=%s WHERE id=%s",
        (state, error, attempt),
    )
    conn.commit()


def tick(now=None, transport=None, config=None):
    config = config or settings()
    if not config.enabled or not config.configured:
        return
    now = now or datetime.now(timezone.utc)
    transport = transport or Telegram(config.token)
    with database() as conn:
        locked = conn.execute(
            "SELECT pg_try_advisory_lock(hashtext(%s)) AS locked", (LOCK,)
        ).fetchone()["locked"]
        conn.commit()
        if not locked:
            return
        try:
            if enroll(conn, config, transport, now):
                candidates = schedule(conn, config, now)
                deliver(conn, config, transport, now, candidates)
        except DeliveryError as error:
            conn.rollback()
            conn.execute(
                "UPDATE notification_state SET last_checked_at=%s,last_error=%s WHERE id=true",
                (now, error.code),
            )
            conn.commit()


@router.get("")
def history(
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
):
    response.headers["Cache-Control"] = "no-store"
    try:
        config = settings()
        with database() as conn:
            state = conn.execute(
                "SELECT identity,enrolled,last_checked_at,last_error FROM notification_state WHERE id=true"
            ).fetchone()
            rows = conn.execute(
                """SELECT id,kind,report_id,status,attempts,created_at,next_attempt_at,
                sent_at,error_code FROM notification_deliveries ORDER BY id DESC LIMIT %s OFFSET %s""",
                (limit, offset),
            ).fetchall()
        matching = state and state["identity"] == config.identity
        return {
            "enabled": config.enabled,
            "configured": config.configured,
            "enrolled": bool(matching and state["enrolled"]),
            "daily_time": config.daily_time,
            "timezone": "Asia/Seoul",
            "last_checked_at": state["last_checked_at"] if matching else None,
            "risk_cooldown_seconds": config.cooldown_seconds,
            "risk_max_age_seconds": config.max_age_seconds,
            "last_error": state["last_error"] if matching else None,
            "deliveries": rows,
            "limit": limit,
            "offset": offset,
        }
    except ValueError:
        raise HTTPException(503, "Invalid notification configuration") from None
    except psycopg.Error:
        raise HTTPException(503, "Notification data store unavailable") from None
