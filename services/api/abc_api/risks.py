"""Current experimental risk evaluations and their observed event lifecycles."""

from datetime import datetime
from typing import Any, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel

from abc_api.job_history import record_job_failures
from abc_api.risk_engine import RULES, evaluate_rules

router = APIRouter(prefix="/api/v1/risks")
SEVERITY = {"WATCH": 1, "WARNING": 2, "CRITICAL": 3}
RiskStatus = Literal["NORMAL", "WATCH", "WARNING", "CRITICAL", "UNKNOWN"]
EventLevel = Literal["WATCH", "WARNING", "CRITICAL"]


class Evaluation(BaseModel):
    rule_id: str
    version: str
    kind: Literal["single", "composite"]
    label: str
    domain: str
    status: RiskStatus
    quality: str
    reason: str
    parameters: dict[str, Any]
    evidence: dict[str, Any]
    validation_status: Literal["EXPERIMENTAL"]
    urgent_alert_eligible: Literal[False]


class Transition(BaseModel):
    at: datetime
    status: RiskStatus
    action: Literal["OPENED", "ESCALATED", "DEESCALATED", "RESOLVED"]


class Event(BaseModel):
    id: int
    rule_id: str
    version: str
    status: EventLevel
    peak_status: EventLevel
    opened_at: datetime
    last_seen_at: datetime
    closed_at: datetime | None
    transitions: list[Transition]


class RiskMonitor(BaseModel):
    evaluated_at: datetime | None
    evaluations: list[Evaluation]
    events: list[Event]


def database():
    return psycopg.connect(
        row_factory=dict_row,
        connect_timeout=3,
        options="-c statement_timeout=10000 -c lock_timeout=5000 -c timezone=UTC",
    )


def monitor(conn):
    latest = conn.execute(
        "SELECT id,evaluated_at FROM risk_runs ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if latest is None:
        return RiskMonitor(evaluated_at=None, evaluations=[], events=[])
    evaluations = conn.execute(
        "SELECT result FROM risk_evaluations WHERE run_id=%s ORDER BY position",
        (latest["id"],),
    ).fetchall()
    events = conn.execute(
        """SELECT e.*, (
               SELECT jsonb_agg(jsonb_build_object(
                   'at',r.evaluated_at,'status',v.result->>'status','action',v.action
               ) ORDER BY v.run_id)
               FROM risk_evaluations v JOIN risk_runs r ON r.id=v.run_id
               WHERE v.event_id=e.id AND v.action IN
                   ('OPENED','ESCALATED','DEESCALATED','RESOLVED')
           ) AS transitions
           FROM (SELECT * FROM risk_events ORDER BY (closed_at IS NULL) DESC,
                 COALESCE(closed_at,last_seen_at) DESC,id DESC LIMIT 100) e
           ORDER BY (closed_at IS NULL) DESC,COALESCE(closed_at,last_seen_at) DESC,id DESC"""
    ).fetchall()
    return RiskMonitor(
        evaluated_at=latest["evaluated_at"],
        evaluations=[row["result"] for row in evaluations],
        events=events,
    )


def save_rule(conn, definition):
    key = (definition["rule_id"], definition["version"])
    conn.execute(
        """INSERT INTO risk_rules (rule_id,version,definition) VALUES (%s,%s,%s)
           ON CONFLICT DO NOTHING""",
        (*key, Jsonb(definition)),
    )
    stored = conn.execute(
        "SELECT definition FROM risk_rules WHERE rule_id=%s AND version=%s", key
    ).fetchone()
    if stored["definition"] != definition:
        raise HTTPException(409, "Changed risk rule requires a new version")


def update_event(conn, evaluation, now):
    key = (evaluation.rule_id, evaluation.version)
    level = evaluation.status
    active = conn.execute(
        """SELECT id,status,peak_status FROM risk_events
           WHERE rule_id=%s AND version=%s AND closed_at IS NULL""",
        key,
    ).fetchone()
    if level == "UNKNOWN":
        return active["id"] if active else None, "UNKNOWN"
    if level == "NORMAL":
        if not active:
            return None, "NORMAL"
        conn.execute(
            "UPDATE risk_events SET closed_at=%s WHERE id=%s", (now, active["id"])
        )
        return active["id"], "RESOLVED"
    if not active:
        opened = conn.execute(
            """INSERT INTO risk_events
               (rule_id,version,status,peak_status,opened_at,last_seen_at)
               VALUES (%s,%s,%s,%s,%s,%s) RETURNING id""",
            (*key, level, level, now, now),
        ).fetchone()
        return opened["id"], "OPENED"
    peak = max((level, active["peak_status"]), key=SEVERITY.__getitem__)
    conn.execute(
        "UPDATE risk_events SET last_seen_at=%s,status=%s,peak_status=%s WHERE id=%s",
        (now, level, peak, active["id"]),
    )
    if level == active["status"]:
        return active["id"], "MAINTAINED"
    if SEVERITY[level] > SEVERITY[active["status"]]:
        return active["id"], "ESCALATED"
    return active["id"], "DEESCALATED"


def observe(conn, now):
    codes = [
        rule["parameters"]["indicator_id"] for rule in RULES if rule["kind"] == "single"
    ]
    rows = conn.execute(
        """SELECT DISTINCT ON (indicator_id,observation_date)
           indicator_id,id,observation_date,value,quality,available_at,release_at,
           point_in_time_verified FROM observations
           WHERE indicator_id=ANY(%s) AND observation_date<=%s
           AND available_at<=%s AND (release_at IS NULL OR release_at<=%s)
           ORDER BY indicator_id,observation_date,available_at DESC,id DESC""",
        (codes, now.date(), now, now),
    )
    observations = {code: [] for code in codes}
    for row in rows:
        observations[row["indicator_id"]].append(row)
    return observations


def evaluate_locked(conn):
    """Persist one evaluation under the caller's shared risk execution lock."""
    run = conn.execute(
        """INSERT INTO risk_runs (evaluated_at) VALUES (clock_timestamp())
           RETURNING id,evaluated_at"""
    ).fetchone()
    now = run["evaluated_at"]
    for definition in RULES:
        save_rule(conn, definition)
    for position, result in enumerate(evaluate_rules(observe(conn, now), now)):
        evaluation = Evaluation.model_validate(result)
        event_id, action = update_event(conn, evaluation, now)
        conn.execute(
            """INSERT INTO risk_evaluations
               (run_id,rule_id,version,position,result,event_id,action)
               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (
                run["id"],
                evaluation.rule_id,
                evaluation.version,
                position,
                Jsonb(evaluation.model_dump(mode="json")),
                event_id,
                action,
            ),
        )


@router.get("", response_model=RiskMonitor)
def latest_risks(response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        with database() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            return monitor(conn)
    except psycopg.Error:
        raise HTTPException(503, "Risk data store unavailable") from None


@router.post(
    "/evaluate",
    response_model=RiskMonitor,
    dependencies=[Depends(record_job_failures("risk"))],
)
def evaluate(response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        with database() as conn:
            # A contender must see the committed event state after acquiring the lock.
            conn.execute("SELECT pg_advisory_xact_lock(hashtext('abc.risks.evaluate'))")
            evaluate_locked(conn)
            return monitor(conn)
    except psycopg.Error:
        raise HTTPException(503, "Risk data store unavailable") from None
