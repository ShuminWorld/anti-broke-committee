"""Daily snapshots of observations, risk conditions and saved analysis summaries."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

import psycopg
from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query, Response
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, JsonValue

from abc_api.catalog import CATALOG
from abc_api.job_history import record_job_failures
from abc_api.report_exports import (
    display_unit,
    export_csv,
    export_json,
    export_xlsx,
    report_rows,
)
from abc_api.risk_engine import evaluate_rules
from abc_api.statistics_engine import ALLOWED_QUALITY, shift_month

router = APIRouter(prefix="/api/v1/reports")
ALGORITHM_VERSION = "market-daily-v3"


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["daily_overview"] = "daily_overview"


class ReportSummary(BaseModel):
    report_id: int
    created_at: datetime
    as_of: datetime
    as_of_kst: str
    algorithm_version: str
    parameters: dict[str, JsonValue]
    validation_status: Literal["EXPERIMENTAL"]


class ExportRow(BaseModel):
    section: str
    label: str
    value: str


class Report(ReportSummary):
    snapshot: dict[str, JsonValue]
    rows: list[ExportRow]


class History(BaseModel):
    items: list[ReportSummary]
    limit: int
    offset: int


def database():
    return psycopg.connect(
        row_factory=dict_row,
        connect_timeout=3,
        options="-c statement_timeout=10000 -c lock_timeout=5000 -c timezone=UTC",
    )


def _quality(row, indicator, as_of):
    if row is None or row["value"] is None or row["quality"] == "MISSING":
        return "MISSING"
    if row["quality"] not in ALLOWED_QUALITY or not Decimal(row["value"]).is_finite():
        return "INVALID"
    if (as_of.date() - date.fromisoformat(row["observation_date"])).days > indicator[
        "stale_after_days"
    ]:
        return "STALE"
    return row["quality"]


def _overview(observations, as_of):
    items = []
    for code, indicator in CATALOG.items():
        rows = sorted(
            (row for row in observations if row["indicator_id"] == code),
            key=lambda row: row["observation_date"],
            reverse=True,
        )
        latest = rows[0] if rows else None
        previous = rows[1] if len(rows) > 1 else None
        quality = _quality(latest, indicator, as_of)
        change = None
        if (
            latest
            and previous
            and quality in ALLOWED_QUALITY
            and previous["quality"] in ALLOWED_QUALITY
        ):
            current_day = date.fromisoformat(latest["observation_date"])
            expected = (
                current_day - timedelta(days=1)
                if indicator["frequency"] == "daily"
                else shift_month(current_day, -1)
            )
            if (
                indicator["frequency"] == "daily"
                and indicator.get("calendar") == "business"
            ):
                while expected.weekday() >= 5:
                    expected -= timedelta(days=1)
            if (
                previous["observation_date"] == expected.isoformat()
                and previous["value"] is not None
            ):
                before = Decimal(previous["value"])
                if before.is_finite():
                    change = str(Decimal(latest["value"]) - before)
        items.append(
            {
                "indicator": indicator,
                "latest": latest,
                "previous": previous,
                "quality": quality,
                "change": change,
                "change_unit": display_unit(indicator, difference=True),
                "freshness": quality
                if quality in {"MISSING", "INVALID", "STALE"}
                else "CURRENT",
            }
        )
    return {"items": items, "total": len(items)}


def _snapshot(conn, as_of):
    # All source tables are read in one statement, also for READ COMMITTED callers.
    source = conn.execute(
        """WITH cutoff AS (SELECT %s::timestamptz AS at)
           SELECT
           (SELECT COALESCE(jsonb_agg(to_jsonb(o)), '[]'::jsonb) FROM (
             SELECT DISTINCT ON (indicator_id,observation_date)
               indicator_id,observation_date,value::text,quality,release_at,
               retrieved_at,available_at,point_in_time_verified,
               fetch_run_id,id AS revision_id
             FROM observations,cutoff
             WHERE observation_date <= (cutoff.at AT TIME ZONE 'UTC')::date
               AND available_at<=cutoff.at
               AND (release_at IS NULL OR release_at<=cutoff.at)
             ORDER BY indicator_id,observation_date,available_at DESC,id DESC
           ) o) AS observations,
           (SELECT to_jsonb(a) FROM analysis_runs a,cutoff
             WHERE created_at<=cutoff.at ORDER BY id DESC LIMIT 1) AS analysis,
           (SELECT to_jsonb(b) FROM backtest_runs b,cutoff
             WHERE created_at<=cutoff.at ORDER BY id DESC LIMIT 1) AS backtest,
           (SELECT to_jsonb(r) FROM risk_runs r,cutoff
             WHERE evaluated_at<=cutoff.at ORDER BY id DESC LIMIT 1) AS risk""",
        (as_of,),
    ).fetchone()
    observations = source["observations"]
    risk_input = {code: [] for code in CATALOG}
    for row in observations:
        if row["indicator_id"] not in risk_input:
            continue
        parsed = dict(
            row,
            id=row["revision_id"],
            observation_date=date.fromisoformat(row["observation_date"]),
        )
        for key in ("available_at", "release_at", "retrieved_at"):
            parsed[key] = datetime.fromisoformat(row[key]) if row[key] else None
        risk_input[row["indicator_id"]].append(parsed)
    risk = source["risk"]
    snapshot = {
        "overview": _overview(observations, as_of),
        "risks": {
            "evaluated_at": as_of.isoformat(),
            "evaluations": evaluate_rules(risk_input, as_of),
            "last_saved_run_id": risk["id"] if risk else None,
            "last_saved_evaluated_at": risk["evaluated_at"] if risk else None,
        },
        "analysis": None,
        "backtest": None,
    }
    for key in ("analysis", "backtest"):
        run = source[key]
        if run is None:
            continue
        summary = {
            "run_id": run["id"],
            "created_at": run["created_at"],
            "algorithm_version": run["algorithm_version"],
            "parameters": run["parameters"],
            "status": run["result"]["status"],
            "point_in_time_verified": run["result"]["point_in_time_verified"],
            "validation_status": "EXPERIMENTAL",
        }
        if key == "analysis":
            for field in (
                "reason",
                "sample_count",
                "used_start",
                "used_end",
                "pearson",
                "spearman",
            ):
                summary[field] = run["result"].get(field)
        else:
            summary["definition"] = run["result"]["definition"]
            summary["splits"] = [
                {
                    field: split[field]
                    for field in (
                        "name",
                        "start",
                        "end",
                        "eligible_months",
                        "unknown_months",
                        "censored_months",
                        "metrics",
                        "baseline",
                    )
                }
                for split in run["result"]["splits"]
            ]
        snapshot[key] = summary
    return snapshot


def create_report(conn, as_of: datetime, idempotency_key: str | None = None):
    """Create within caller transaction; repeated scheduler keys return the saved report."""
    if as_of.utcoffset() is None:
        raise ValueError("as_of must have a timezone")
    as_of = as_of.astimezone(timezone.utc)
    row = conn.execute(
        """INSERT INTO reports(as_of,idempotency_key,document) VALUES (%s,%s,'{}')
           ON CONFLICT (idempotency_key) DO NOTHING RETURNING id,created_at""",
        (as_of, idempotency_key),
    ).fetchone()
    if row is None:
        return conn.execute(
            "SELECT document FROM reports WHERE idempotency_key=%s", (idempotency_key,)
        ).fetchone()["document"]
    document = {
        "report_id": row["id"],
        "created_at": row["created_at"].isoformat(),
        "as_of": as_of.isoformat(),
        "as_of_kst": as_of.astimezone(ZoneInfo("Asia/Seoul")).isoformat(),
        "algorithm_version": ALGORITHM_VERSION,
        "parameters": {"kind": "daily_overview"},
        "validation_status": "EXPERIMENTAL",
        "snapshot": _snapshot(conn, as_of),
    }
    document["rows"] = report_rows(document)
    document = Report.model_validate(document).model_dump(mode="json")
    conn.execute(
        "UPDATE reports SET document=%s WHERE id=%s", (Jsonb(document), row["id"])
    )
    return document


@router.post(
    "", response_model=Report, dependencies=[Depends(record_job_failures("report"))]
)
def create(
    response: Response, request: Annotated[ReportRequest, Body()] = ReportRequest()
):
    response.headers["Cache-Control"] = "no-store"
    try:
        with database() as conn:
            return create_report(conn, datetime.now(timezone.utc))
    except psycopg.Error:
        raise HTTPException(503, "Report data store unavailable") from None


@router.get("", response_model=History)
def history(
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
):
    response.headers["Cache-Control"] = "no-store"
    try:
        with database() as conn:
            rows = conn.execute(
                "SELECT document - 'snapshot' - 'rows' AS summary FROM reports ORDER BY id DESC LIMIT %s OFFSET %s",
                (limit, offset),
            ).fetchall()
            return History(
                items=[row["summary"] for row in rows], limit=limit, offset=offset
            )
    except psycopg.Error:
        raise HTTPException(503, "Report data store unavailable") from None


def saved_report(conn, report_id):
    row = conn.execute(
        "SELECT document FROM reports WHERE id=%s", (report_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Unknown report")
    return row["document"]


@router.get("/{report_id}", response_model=Report)
def detail(report_id: Annotated[int, Path(ge=1, le=2**63 - 1)], response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        with database() as conn:
            return saved_report(conn, report_id)
    except psycopg.Error:
        raise HTTPException(503, "Report data store unavailable") from None


@router.get("/{report_id}/export/{format}")
def export(
    report_id: Annotated[int, Path(ge=1, le=2**63 - 1)],
    format: Literal["csv", "json", "xlsx"],
):
    try:
        with database() as conn:
            report = saved_report(conn, report_id)
    except psycopg.Error:
        raise HTTPException(503, "Report data store unavailable") from None
    renderer, mime = {
        "csv": (export_csv, "text/csv; charset=utf-8"),
        "json": (export_json, "application/json"),
        "xlsx": (
            export_xlsx,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
    }[format]
    return Response(
        renderer(report),
        media_type=mime,
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": f'attachment; filename="abc-report-{report_id}.{format}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
