"""Monthly correlation requests, snapshot loading and execution evidence."""

from datetime import date, datetime, timezone
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from abc_api.catalog import CATALOG
from abc_api.job_history import record_job_failures
from abc_api.schemas import Indicator
from abc_api.statistics_engine import analyze

ALGORITHM_VERSION = "m3-monthly-v1"
MAX_INPUT_REVISIONS = 250_000
router = APIRouter(prefix="/api/v1/analysis")


class CorrelationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    x_id: str
    y_id: str
    start: date
    end: date
    mode: Literal["strict", "retrospective"] = "strict"
    transform: Literal["level", "difference", "pct_change", "zscore"] = "difference"
    window: int = Field(default=12, ge=3, le=60)
    max_lag: int = Field(default=6, ge=0, le=12)

    @model_validator(mode="after")
    def validate_comparison(self):
        if self.x_id not in CATALOG or self.y_id not in CATALOG:
            raise ValueError("Unknown indicator")
        if self.x_id == self.y_id:
            raise ValueError("Select two different indicators")
        if self.start < date(2000, 1, 1) or self.start > self.end:
            raise ValueError("Invalid analysis interval")
        if self.end > datetime.now(timezone.utc).date():
            raise ValueError("Analysis interval extends into the future")
        return self


class Pair(BaseModel):
    month: date
    x: float = Field(allow_inf_nan=False)
    y: float = Field(allow_inf_nan=False)


class RollingResult(BaseModel):
    month: date
    n: int
    pearson: float | None = Field(allow_inf_nan=False)
    spearman: float | None = Field(allow_inf_nan=False)
    reason: str | None


class LagResult(BaseModel):
    lag: int
    n: int
    pearson: float | None = Field(allow_inf_nan=False)
    spearman: float | None = Field(allow_inf_nan=False)
    reason: str | None


class CorrelationResult(BaseModel):
    run_id: int
    algorithm_version: str
    parameters: CorrelationRequest
    x_indicator: Indicator
    y_indicator: Indicator
    status: Literal["OK", "UNKNOWN"]
    reason: str | None
    point_in_time_verified: bool
    sample_count: int
    used_start: date | None
    used_end: date | None
    pearson: float | None = Field(allow_inf_nan=False)
    spearman: float | None = Field(allow_inf_nan=False)
    pairs: list[Pair]
    rolling: list[RollingResult]
    lags: list[LagResult]
    warnings: list[str]
    input_revision_ids: list[int]


@router.post(
    "/correlation",
    response_model=CorrelationResult,
    dependencies=[Depends(record_job_failures("analysis"))],
)
def correlation(request: CorrelationRequest, response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        with psycopg.connect(
            row_factory=dict_row,
            connect_timeout=3,
            options="-c statement_timeout=10000 -c lock_timeout=5000",
        ) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            rows = conn.execute(
                """SELECT indicator_id,id AS revision_id,observation_date,value,
                   quality,available_at,release_at,point_in_time_verified
                   FROM observations
                   WHERE indicator_id IN (%s,%s)
                   AND observation_date BETWEEN %s AND %s
                   ORDER BY indicator_id,observation_date,id
                   LIMIT %s""",
                (
                    request.x_id,
                    request.y_id,
                    request.start,
                    request.end,
                    MAX_INPUT_REVISIONS + 1,
                ),
            ).fetchall()
            if len(rows) > MAX_INPUT_REVISIONS:
                raise HTTPException(
                    422, "Too many input revisions; narrow the interval"
                )
            x_rows = [row for row in rows if row["indicator_id"] == request.x_id]
            y_rows = [row for row in rows if row["indicator_id"] == request.y_id]
            result = analyze(
                x_rows,
                y_rows,
                CATALOG[request.x_id]["frequency"],
                CATALOG[request.y_id]["frequency"],
                request.start,
                request.end,
                request.mode,
                request.transform,
                request.window,
                request.max_lag,
            )
            parameters = request.model_dump(mode="json")
            # Validate before persistence so a broken engine result cannot be committed.
            validated = CorrelationResult(
                **result,
                run_id=0,
                algorithm_version=ALGORITHM_VERSION,
                parameters=request,
                x_indicator=CATALOG[request.x_id],
                y_indicator=CATALOG[request.y_id],
            )
            output = validated.model_dump(mode="json", exclude={"run_id"})
            run_id = conn.execute(
                """INSERT INTO analysis_runs
                   (algorithm_version,parameters,input_revision_ids,result)
                   VALUES (%s,%s,%s,%s) RETURNING id""",
                (
                    ALGORITHM_VERSION,
                    Jsonb(parameters),
                    Jsonb(validated.input_revision_ids),
                    Jsonb(output),
                ),
            ).fetchone()["id"]
            return validated.model_copy(update={"run_id": run_id})
    except psycopg.Error:
        raise HTTPException(503, "Analysis data store unavailable") from None
