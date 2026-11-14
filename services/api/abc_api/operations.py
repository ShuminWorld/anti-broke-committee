"""Read-only operational snapshot of persisted execution and backup evidence."""

import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Literal

import psycopg
from fastapi import APIRouter, HTTPException, Response
from psycopg.rows import dict_row
from pydantic import AwareDatetime, BaseModel, StrictBool, ValidationError

from abc_api.catalog import CATALOG

router = APIRouter(prefix="/api/v1")
BACKUP_STATE = Path("/var/lib/abc-ops/backup.json")


class Backup(BaseModel):
    status: Literal["RUNNING", "SUCCESS", "FAILED", "UNKNOWN"] = "UNKNOWN"
    started_at: AwareDatetime | None = None
    finished_at: AwareDatetime | None = None
    last_success_at: AwareDatetime | None = None
    last_failure_at: AwareDatetime | None = None
    error_code: (
        Literal[
            "BACKUP_CONFIG",
            "BACKUP_DUMP",
            "BACKUP_REPLICA",
            "BACKUP_VERIFY",
            "BACKUP_RETENTION",
            "BACKUP_INTERNAL",
            "BACKUP_STATE_UNREADABLE",
        ]
        | None
    ) = None
    replica_verified: StrictBool = False
    restore_verified: StrictBool = False


def read_backup(path):
    try:
        with path.open("rb") as stream:
            data = stream.read(8193)
        if len(data) > 8192:
            raise ValueError
        state = json.loads(data)
        if not isinstance(state, dict) or not {"status", "started_at"} <= state.keys():
            raise ValueError
        return Backup.model_validate(state)
    except FileNotFoundError:
        return Backup()
    except OSError, ValueError, ValidationError:
        return Backup(error_code="BACKUP_STATE_UNREADABLE")


class Job(BaseModel):
    id: str
    status: Literal[
        "SUCCESS", "FAILED", "UNKNOWN", "PENDING", "RETRY", "SENDING", "CANCELLED"
    ]
    last_success_at: datetime | None
    last_failure_at: datetime | None
    error_code: str | None


class Indicator(BaseModel):
    id: str
    observation_date: date | None
    lag_days: int | None
    stale_after_days: int
    freshness: Literal["MISSING", "STALE", "CURRENT"]


class Operations(BaseModel):
    checked_at: datetime
    jobs: list[Job]
    indicators: list[Indicator]
    backup: Backup


def job(job_id, success=None, failure=None, reason=None, status=None):
    if status is None:
        if failure is not None and (success is None or failure >= success):
            status = "FAILED"
        else:
            status = "SUCCESS" if success else "UNKNOWN"
    return Job(
        id=job_id,
        status=status,
        last_success_at=success,
        last_failure_at=failure,
        error_code=reason,
    )


def collect_status(conn, today):
    jobs = []
    indicators = []
    for item, meta in CATALOG.items():
        run = conn.execute(
            """
            SELECT max(retrieved_at) FILTER (WHERE status='SUCCEEDED') AS success,
                   max(retrieved_at) FILTER (WHERE status='FAILED') AS failure
            FROM source_fetch_runs WHERE indicator_id=%s
        """,
            (item,),
        ).fetchone()
        failure = conn.execute(
            """
            SELECT error FROM source_fetch_runs WHERE indicator_id=%s AND status='FAILED'
            ORDER BY retrieved_at DESC,id DESC LIMIT 1
        """,
            (item,),
        ).fetchone()
        reason = None
        if failure:
            reason = {
                "HTTPError": "SOURCE_HTTP_ERROR",
                "URLError": "SOURCE_UNAVAILABLE",
                "TimeoutError": "SOURCE_TIMEOUT",
                "ValueError": "SOURCE_INVALID_DATA",
                "UnicodeDecodeError": "SOURCE_INVALID_DATA",
                "OperationalError": "DATA_STORE_UNAVAILABLE",
            }.get(failure["error"], "COLLECTION_FAILED")
        jobs.append(job(f"collect:{item}", run["success"], run["failure"], reason))
        row = conn.execute(
            """
            SELECT observation_date, value IS NULL AS missing FROM observations
            WHERE indicator_id=%s ORDER BY observation_date DESC,id DESC LIMIT 1
        """,
            (item,),
        ).fetchone()
        observed = row["observation_date"] if row else None
        lag = (today - observed).days if observed else None
        threshold = meta["stale_after_days"]
        freshness = (
            "MISSING"
            if not row or row["missing"]
            else "STALE"
            if lag > threshold
            else "CURRENT"
        )
        indicators.append(
            Indicator(
                id=item,
                observation_date=observed,
                lag_days=lag,
                stale_after_days=threshold,
                freshness=freshness,
            )
        )
    return jobs, indicators


def telegram_job(conn):
    latest = conn.execute("""
        SELECT status,coalesce(sent_at,attempted_at,created_at) AS updated_at FROM notification_deliveries
        ORDER BY coalesce(sent_at,attempted_at,created_at) DESC,id DESC LIMIT 1
    """).fetchone()
    success = conn.execute(
        "SELECT max(sent_at) AS t FROM notification_deliveries"
    ).fetchone()["t"]
    failure = conn.execute("""
        SELECT attempted_at AS failed_at,error_code FROM notification_attempts
        WHERE status IN ('RETRY','UNKNOWN','FAILED')
        UNION ALL
        SELECT last_checked_at,last_error FROM notification_state
        WHERE last_error IS NOT NULL AND last_checked_at IS NOT NULL
        ORDER BY failed_at DESC LIMIT 1
    """).fetchone()
    reason = failure["error_code"] if failure else None
    if reason and not (
        reason
        in {
            "TRANSPORT_UNCERTAIN",
            "TELEGRAM_REJECTED",
            "INVALID_SEND_RESPONSE",
            "INVALID_UPDATES",
            "INTERRUPTED_SEND",
            "POSTER_MISSING_REPORT",
            "POSTER_INVALID",
            "POSTER_UNAVAILABLE",
        }
        or re.fullmatch(r"(TELEGRAM|POSTER)_HTTP_[1-5][0-9]{2}", reason)
    ):
        reason = "DELIVERY_FAILED"
    status = latest["status"] if latest else "UNKNOWN"
    if failure and (not latest or failure["failed_at"] > latest["updated_at"]):
        status = "FAILED"
    return job(
        "telegram",
        success,
        failure["failed_at"] if failure else None,
        reason,
        "SUCCESS" if status == "SENT" else status,
    )


@router.get("/operations", response_model=Operations)
def operations(response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        with psycopg.connect(
            row_factory=dict_row, connect_timeout=3, options="-c statement_timeout=5000"
        ) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            checked = conn.execute("SELECT now() AS t").fetchone()["t"]
            jobs, indicators = collect_status(conn, checked.date())
            failures = {
                r["job"]: r
                for r in conn.execute("""
                SELECT DISTINCT ON (job) job,failed_at,error_code FROM job_failures
                ORDER BY job,failed_at DESC,id DESC
            """)
            }
            for row in conn.execute("""
                SELECT 'analysis' AS job, max(created_at) AS success FROM analysis_runs UNION ALL
                SELECT 'risk', max(evaluated_at) FROM risk_runs UNION ALL
                SELECT 'backtest', max(created_at) FROM backtest_runs UNION ALL
                SELECT 'report', max(created_at) FROM reports
            """):
                failed = failures.get(row["job"], {})
                code = failed.get("error_code")
                if code and code != "DATA_STORE_UNAVAILABLE":
                    code = "EXECUTION_FAILED"
                jobs.append(
                    job(row["job"], row["success"], failed.get("failed_at"), code)
                )
            jobs.append(telegram_job(conn))
    except psycopg.Error:
        raise HTTPException(
            503,
            "Operations data store unavailable",
            headers={"Cache-Control": "no-store"},
        ) from None
    return Operations(
        checked_at=checked,
        jobs=jobs,
        indicators=indicators,
        backup=read_backup(BACKUP_STATE),
    )
