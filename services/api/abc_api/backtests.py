"""Historical validation runs and immutable, versioned evidence."""

from datetime import date, datetime, timezone
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, JsonValue, model_validator

from abc_api.backtest_engine import run_backtest
from abc_api.job_history import record_job_failures
from abc_api.risk_engine import RULES
from abc_api.statistics_engine import full_months

router = APIRouter(prefix="/api/v1/backtests")
ALGORITHM_VERSION = "m5-monthly-v1"
FIRST_DATE = date(2000, 1, 1)
MAX_INPUT_REVISIONS = 250_000
TARGET_SERIES = "IRSTCI01KRM156N"


class Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: str = "us-dff-level"
    start: date
    end: date
    mode: Literal["strict", "retrospective"] = "strict"


class BacktestRequest(Parameters):
    @model_validator(mode="after")
    def valid_interval_and_rule(self):
        if self.rule_id not in {rule["rule_id"] for rule in RULES}:
            raise ValueError("Unknown risk rule")
        if (
            not FIRST_DATE
            <= self.start
            <= self.end
            <= datetime.now(timezone.utc).date()
        ):
            raise ValueError("Invalid backtest interval")
        if not full_months(self.start, self.end):
            raise ValueError("Select at least one complete calendar month")
        return self


class BacktestSummary(BaseModel):
    run_id: int
    created_at: datetime
    algorithm_version: str
    parameters: Parameters


class Metrics(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    alerts: int
    events: int
    hits: int
    false_alarms: int
    misses: int
    negative_opportunities: int
    false_positive_opportunities: int
    precision: float | None
    recall: float | None
    false_alarm_rate: float | None
    mean_lead_months: float | None


class Split(BaseModel):
    model_config = ConfigDict(extra="allow")
    name: Literal["train", "validation", "test"]
    start: date | None
    end: date | None
    months: int
    eligible_months: int
    unknown_months: int
    censored_months: int
    metrics: Metrics
    baseline: Metrics
    failures: list[dict[str, JsonValue]]
    matches: list[dict[str, JsonValue]]


class BacktestResult(BaseModel):
    model_config = ConfigDict(extra="allow")
    status: Literal["OK", "UNKNOWN"]
    point_in_time_verified: bool
    input_revision_ids: list[int]
    predictor_revision_ids: list[int]
    outcome_revision_ids: list[int]
    definition: dict[str, JsonValue]
    splits: list[Split]


class BacktestRun(BacktestSummary):
    rule_definitions: list[dict[str, JsonValue]]
    result: BacktestResult


class History(BaseModel):
    items: list[BacktestSummary]
    limit: int
    offset: int


def database():
    return psycopg.connect(
        row_factory=dict_row,
        connect_timeout=3,
        options="-c statement_timeout=10000 -c lock_timeout=5000",
    )


def definitions_for(rule_id):
    chosen = next(rule for rule in RULES if rule["rule_id"] == rule_id)
    components = chosen["parameters"].get("components", [])
    return [rule for rule in RULES if rule["rule_id"] in [rule_id, *components]]


def observations_for(conn, definitions, end):
    indicators = {TARGET_SERIES}
    for rule in definitions:
        if rule["kind"] == "single":
            indicators.add(rule["parameters"]["indicator_id"])
    # Include pre-period history for ongoing episodes, stale inputs and label onset.
    # Never reduce revisions to today's latest value before strict replay.
    rows = conn.execute(
        """SELECT indicator_id,id,observation_date,value,quality,
                  available_at,release_at,point_in_time_verified
           FROM observations
           WHERE indicator_id=ANY(%s) AND observation_date BETWEEN %s AND %s
             AND available_at<=CURRENT_TIMESTAMP
             AND (release_at IS NULL OR release_at<=CURRENT_TIMESTAMP)
           ORDER BY indicator_id,observation_date,id LIMIT %s""",
        (sorted(indicators), FIRST_DATE, end, MAX_INPUT_REVISIONS + 1),
    ).fetchall()
    if len(rows) > MAX_INPUT_REVISIONS:
        raise HTTPException(422, "Backtest input exceeds the revision limit")
    observations = {indicator: [] for indicator in indicators}
    for row in rows:
        observations[row["indicator_id"]].append(row)
    return observations


@router.post(
    "",
    response_model=BacktestRun,
    dependencies=[Depends(record_job_failures("backtest"))],
)
def execute(request: BacktestRequest, response: Response):
    response.headers["Cache-Control"] = "no-store"
    definitions = definitions_for(request.rule_id)
    try:
        with database() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            output = run_backtest(
                observations=observations_for(conn, definitions, request.end),
                start=request.start,
                end=request.end,
                mode=request.mode,
                rule_id=request.rule_id,
            )
            result = BacktestResult.model_validate(output)
            row = conn.execute(
                """INSERT INTO backtest_runs(algorithm_version,parameters,rule_definitions,result)
                   VALUES (%s,%s,%s,%s) RETURNING id AS run_id,created_at""",
                (
                    ALGORITHM_VERSION,
                    Jsonb(request.model_dump(mode="json")),
                    Jsonb(definitions),
                    Jsonb(result.model_dump(mode="json")),
                ),
            ).fetchone()
            return BacktestRun(
                **row,
                algorithm_version=ALGORITHM_VERSION,
                parameters=request,
                rule_definitions=definitions,
                result=result,
            )
    except psycopg.Error:
        raise HTTPException(503, "Backtest data store unavailable") from None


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
                """SELECT id AS run_id,created_at,algorithm_version,parameters
                   FROM backtest_runs ORDER BY id DESC LIMIT %s OFFSET %s""",
                (limit, offset),
            ).fetchall()
            return History(items=rows, limit=limit, offset=offset)
    except psycopg.Error:
        raise HTTPException(503, "Backtest data store unavailable") from None


@router.get("/{run_id}", response_model=BacktestRun)
def detail(run_id: Annotated[int, Path(ge=1, le=2**63 - 1)], response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        with database() as conn:
            row = conn.execute(
                """SELECT id AS run_id,created_at,algorithm_version,parameters,
                          rule_definitions,result FROM backtest_runs WHERE id=%s""",
                (run_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(404, "Unknown backtest run")
            return BacktestRun(**row)
    except psycopg.Error:
        raise HTTPException(503, "Backtest data store unavailable") from None
