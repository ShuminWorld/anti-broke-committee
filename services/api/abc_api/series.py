"""Read-only catalog and point-in-time-safe observation contracts."""

from datetime import date, datetime, timezone
from typing import Annotated
from zoneinfo import ZoneInfo

import psycopg
from fastapi import APIRouter, HTTPException, Query
from psycopg.rows import dict_row

from abc_api.catalog import CATALOG
from abc_api.schemas import Indicators, Overview, Series

router = APIRouter(prefix="/api/v1")


@router.get("/indicators", response_model=Indicators)
def indicators():
    return {"items": list(CATALOG.values()), "total": len(CATALOG)}


@router.get("/overview", response_model=Overview)
def overview():
    now = datetime.now(timezone.utc)
    try:
        with psycopg.connect(
            row_factory=dict_row, connect_timeout=3, options="-c statement_timeout=5000"
        ) as conn:
            rows = conn.execute(
                """SELECT DISTINCT ON (indicator_id) indicator_id,
                   observation_date,value,quality,release_at,retrieved_at,available_at,
                   point_in_time_verified,fetch_run_id,id AS revision_id
                   FROM observations
                   ORDER BY indicator_id,observation_date DESC,id DESC"""
            ).fetchall()
    except psycopg.Error:
        raise HTTPException(503, "Data store unavailable") from None
    latest = {row.pop("indicator_id"): row for row in rows}
    items = []
    for indicator_id, indicator in CATALOG.items():
        today = now.astimezone(ZoneInfo(indicator["timezone"])).date()
        observation = latest.get(indicator_id)
        freshness = "MISSING"
        if observation is not None and observation["value"] is not None:
            observation["value"] = str(observation["value"])
            freshness = (
                "STALE"
                if (today - observation["observation_date"]).days
                > indicator["stale_after_days"]
                else "CURRENT"
            )
        items.append(
            {"indicator": indicator, "latest": observation, "freshness": freshness}
        )
    return {"items": items, "total": len(items)}


@router.get("/series/{indicator_id}", response_model=Series)
def series(
    indicator_id: str,
    start: date = date(2000, 1, 1),
    end: date | None = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
):
    if indicator_id not in CATALOG:
        raise HTTPException(404, "Unknown indicator")
    today = datetime.now(ZoneInfo(CATALOG[indicator_id]["timezone"])).date()
    end = end or today
    if start > end or start < date(2000, 1, 1) or end > today:
        raise HTTPException(422, "Invalid observation interval")
    try:
        with psycopg.connect(
            row_factory=dict_row, connect_timeout=3, options="-c statement_timeout=5000"
        ) as conn:
            rows = conn.execute(
                """SELECT DISTINCT ON (observation_date)
                   observation_date,value,quality,release_at,retrieved_at,available_at,
                   point_in_time_verified,fetch_run_id,id AS revision_id
                   FROM observations WHERE indicator_id=%s AND observation_date BETWEEN %s AND %s
                   ORDER BY observation_date,id DESC LIMIT %s OFFSET %s""",
                (indicator_id, start, end, limit + 1, offset),
            ).fetchall()
            summary = conn.execute(
                """WITH current AS (
                   SELECT DISTINCT ON (observation_date) observation_date,value,quality
                   FROM observations WHERE indicator_id=%s ORDER BY observation_date,id DESC
                   ) SELECT min(observation_date) AS first, max(observation_date) AS last,
                   max(observation_date) FILTER (WHERE value IS NOT NULL) AS latest,
                   (array_agg(value IS NULL ORDER BY observation_date DESC))[1]
                   AS latest_missing,
                   count(*) AS count, count(*) FILTER (WHERE quality='MISSING') AS missing
                   FROM current""",
                (indicator_id,),
            ).fetchone()
            latest = summary["latest"]
    except psycopg.Error:
        raise HTTPException(503, "Data store unavailable") from None
    for row in rows:
        if row["value"] is not None:
            row["value"] = str(row["value"])
    freshness = (
        "MISSING"
        if latest is None or summary["latest_missing"]
        else (
            "STALE"
            if (today - latest).days > CATALOG[indicator_id]["stale_after_days"]
            else "CURRENT"
        )
    )
    expected = 0
    if summary["first"] is not None:
        first, last = summary["first"], summary["last"]
        expected = (
            (last.year - first.year) * 12 + last.month - first.month + 1
            if CATALOG[indicator_id]["frequency"] == "monthly"
            else (last - first).days + 1
        )
    trading = CATALOG[indicator_id].get("calendar") == "business"
    return {
        "quality_summary": {
            "available_start": summary["first"],
            "available_end": summary["last"],
            "missing_value_count": summary["missing"],
            "absent_period_count": None if trading else expected - summary["count"],
            "scope": (
                "retained trading observations; exchange holidays are not enumerated and absent periods are not estimated"
                if trading
                else "retained history; gaps are reported without filling observations"
            ),
        },
        "indicator": CATALOG[indicator_id],
        "items": rows[:limit],
        "limit": limit,
        "offset": offset,
        "has_more": len(rows) > limit,
        "latest_observation_date": latest,
        "freshness": freshness,
        "point_in_time_verified": False,
    }
