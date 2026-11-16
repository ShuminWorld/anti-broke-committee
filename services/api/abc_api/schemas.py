"""Public API response schemas."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class Indicator(BaseModel):
    id: str
    country: str
    name: str
    source: str
    institution: str
    unit: str
    currency: str | None
    frequency: Literal["daily", "monthly"]
    timezone: str
    definition: str
    source_url: str
    terms_url: str
    citation: str
    available_start: str | None
    collection_start: str
    stale_after_days: int
    calendar: Literal["calendar", "business"] = "calendar"
    category: str = "rates"
    price_basis: str | None = None


class Indicators(BaseModel):
    items: list[Indicator]
    total: int


class Observation(BaseModel):
    observation_date: date
    value: str | None
    quality: Literal["PROVISIONAL", "MISSING", "INVALID", "VALIDATED"]
    release_at: datetime | None
    retrieved_at: datetime
    available_at: datetime
    point_in_time_verified: bool
    fetch_run_id: int
    revision_id: int


class OverviewItem(BaseModel):
    indicator: Indicator
    latest: Observation | None
    freshness: Literal["MISSING", "STALE", "CURRENT"]


class Overview(BaseModel):
    items: list[OverviewItem]
    total: int


class QualitySummary(BaseModel):
    available_start: date | None
    available_end: date | None
    missing_value_count: int
    absent_period_count: int | None
    scope: str


class Series(BaseModel):
    indicator: Indicator
    items: list[Observation]
    limit: int
    offset: int
    has_more: bool
    latest_observation_date: date | None
    freshness: Literal["MISSING", "STALE", "CURRENT"]
    point_in_time_verified: bool
    quality_summary: QualitySummary
