"""Monthly exploratory statistics with explicit availability and calendar gaps."""

import calendar
import math
import statistics
from datetime import date, datetime, time, timezone

ALLOWED_QUALITY = {"VALIDATED", "PROVISIONAL"}


def shift_month(month: date, offset: int) -> date:
    year, index = divmod(month.year * 12 + month.month - 1 + offset, 12)
    return date(year, index + 1, 1)


def full_months(start: date, end: date) -> list[date]:
    month = start.replace(day=1)
    if start.day != 1:
        month = shift_month(month, 1)
    result = []
    while shift_month(month, 1) <= end or (
        month.year == end.year
        and month.month == end.month
        and end.day == calendar.monthrange(end.year, end.month)[1]
    ):
        result.append(month)
        month = shift_month(month, 1)
    return result


def monthly_values(
    rows: list[dict], frequency: str, months: list[date], mode: str
) -> tuple[dict[date, float], list[dict]]:
    """Select the available revision before validating values, never fall back."""
    by_month: dict[date, list[dict]] = {}
    for row in rows:
        observed = row["observation_date"]
        by_month.setdefault(observed.replace(day=1), []).append(row)
    values = {}
    inputs = []
    for month in months:
        last_day = calendar.monthrange(month.year, month.month)[1]
        cutoff = datetime.combine(month.replace(day=last_day), time.max, timezone.utc)
        current = {}
        for row in by_month.get(month, []):
            if mode == "strict" and (
                row["available_at"] > cutoff
                or (row.get("release_at") is not None and row["release_at"] > cutoff)
            ):
                continue
            observed = row["observation_date"]
            revision = row.get("revision_id", row.get("id"))
            order = (row["available_at"], revision) if mode == "strict" else revision
            if observed not in current or order > current[observed][0]:
                current[observed] = (order, row)
        expected = (
            {month.replace(day=day) for day in range(1, last_day + 1)}
            if frequency == "daily"
            else {month}
        )
        selected = [current[observed][1] for observed in sorted(current)]
        inputs.extend(selected)
        if set(current) != expected:
            continue
        numeric = []
        for row in selected:
            if row["quality"] not in ALLOWED_QUALITY or row["value"] is None:
                break
            value = float(row["value"])
            if not math.isfinite(value):
                break
            numeric.append(value)
        if len(numeric) != len(selected):
            continue
        try:
            average = statistics.fmean(numeric)
        except OverflowError:
            continue
        if math.isfinite(average):
            values[month] = average
    return values, inputs


def transform_values(values: dict[date, float], transform: str) -> dict[date, float]:
    if transform == "level":
        return dict(values)
    transformed = {}
    history = []
    for month, value in sorted(values.items()):
        if transform == "zscore":
            history.append(value)
            if len(history) < 2:
                continue
            try:
                deviation = statistics.stdev(history)
                center = statistics.fmean(history)
            except statistics.StatisticsError, OverflowError:
                continue
            if deviation == 0:
                continue
            result = (value - center) / deviation
        else:
            previous = values.get(shift_month(month, -1))
            if previous is None:
                continue
            if transform == "difference":
                result = value - previous
            else:
                if previous == 0:
                    continue
                result = (value / previous - 1) * 100
        if math.isfinite(result):
            transformed[month] = result
    return transformed


def average_ranks(values: list[float]) -> list[float]:
    ordered = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0] * len(values)
    first = 0
    while first < len(ordered):
        last = first + 1
        while last < len(ordered) and values[ordered[last]] == values[ordered[first]]:
            last += 1
        rank = (first + 1 + last) / 2
        for position in range(first, last):
            ranks[ordered[position]] = rank
        first = last
    return ranks


def coefficients(pairs: list[tuple[float, float]]) -> dict:
    count = len(pairs)
    empty = {"n": count, "pearson": None, "spearman": None}
    if count < 3:
        return {**empty, "reason": "INSUFFICIENT_PAIRS"}
    x, y = map(list, zip(*pairs))
    if min(x) == max(x) or min(y) == max(y):
        return {**empty, "reason": "CONSTANT_SERIES"}
    try:
        pearson = statistics.correlation(x, y)
        spearman = statistics.correlation(average_ranks(x), average_ranks(y))
    except statistics.StatisticsError, OverflowError, ValueError:
        return {**empty, "reason": "NON_FINITE_RESULT"}
    if not math.isfinite(pearson) or not math.isfinite(spearman):
        return {**empty, "reason": "NON_FINITE_RESULT"}
    return {
        "n": count,
        "pearson": max(-1.0, min(1.0, pearson)),
        "spearman": max(-1.0, min(1.0, spearman)),
        "reason": None,
    }


def analyze(
    x_rows: list[dict],
    y_rows: list[dict],
    x_frequency: str,
    y_frequency: str,
    start: date,
    end: date,
    mode: str,
    transform: str,
    window: int,
    max_lag: int,
) -> dict:
    if x_frequency not in {"daily", "monthly"} or y_frequency not in {
        "daily",
        "monthly",
    }:
        raise ValueError("Unsupported frequency")
    if mode not in {"strict", "retrospective"}:
        raise ValueError("Unsupported availability mode")
    if transform not in {"level", "difference", "pct_change", "zscore"}:
        raise ValueError("Unsupported transformation")
    if start > end or not 3 <= window <= 60 or not 0 <= max_lag <= 12:
        raise ValueError("Invalid analysis bounds")
    months = full_months(start, end)
    x_monthly, x_inputs = monthly_values(x_rows, x_frequency, months, mode)
    y_monthly, y_inputs = monthly_values(y_rows, y_frequency, months, mode)
    x_values = transform_values(x_monthly, transform)
    y_values = transform_values(y_monthly, transform)
    paired = {
        month: (x_values[month], y_values[month])
        for month in months
        if month in x_values and month in y_values
    }
    result = coefficients(list(paired.values()))
    rolling = []
    for index, month in enumerate(months):
        trailing = months[max(0, index - window + 1) : index + 1]
        available = [paired[period] for period in trailing if period in paired]
        item = coefficients(available)
        if len(trailing) != window or len(available) != window:
            item = {
                "n": len(available),
                "pearson": None,
                "spearman": None,
                "reason": "INCOMPLETE_WINDOW",
            }
        rolling.append({"month": month.isoformat(), **item})
    lags = []
    for lag in range(-max_lag, max_lag + 1):
        pairs = [
            (value, y_values[shift_month(month, lag)])
            for month, value in x_values.items()
            if shift_month(month, lag) in y_values
        ]
        lags.append({"lag": lag, **coefficients(pairs)})
    inputs = x_inputs + y_inputs
    warnings = [
        "Correlation and lag do not establish causation or predictive power.",
        "Sample counts are observed pairs, not a verified independent sample size.",
        "Only complete calendar months are used; missing periods are not filled.",
        "Undefined or non-finite aggregates and transformations are unavailable.",
    ]
    if mode == "retrospective":
        warnings.append(
            "Retrospective analysis uses latest revisions, not historical vintages."
        )
    elif not paired:
        warnings.append(
            "No paired monthly values were available at their month-end cutoffs."
        )
    if any(row["quality"] == "PROVISIONAL" for row in inputs):
        warnings.append("Inputs include PROVISIONAL data.")
    if transform == "level":
        warnings.append("Correlation of levels can be spurious.")
    if transform == "zscore":
        warnings.append(
            "Z-scores use expanding past-and-current sample mean and deviation."
        )
    if transform == "pct_change":
        warnings.append("Percent changes with zero denominators are unavailable.")
    if max_lag > 0:
        warnings.append(
            "Multiple lag exploration can overfit; no best lag is selected."
        )
    if len(paired) < 30:
        warnings.append("Small sample: fewer than 30 observed pairs.")
    verified = (
        mode == "strict"
        and bool(paired)
        and all(row.get("point_in_time_verified", False) for row in inputs)
    )
    if not verified:
        warnings.append("Historical point-in-time reproduction is not verified.")
    return {
        "status": "OK" if result["reason"] is None else "UNKNOWN",
        "reason": result["reason"],
        "point_in_time_verified": verified,
        "sample_count": len(paired),
        "used_start": next(iter(paired)).isoformat() if paired else None,
        "used_end": next(reversed(paired)).isoformat() if paired else None,
        "pearson": result["pearson"],
        "spearman": result["spearman"],
        "pairs": [
            {"month": month.isoformat(), "x": x, "y": y}
            for month, (x, y) in paired.items()
        ],
        "rolling": rolling,
        "lags": lags,
        "warnings": warnings,
        "input_revision_ids": sorted(
            {row.get("revision_id", row.get("id")) for row in inputs}
        ),
    }
