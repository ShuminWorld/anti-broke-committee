"""Evaluate versioned experimental rate rules at one information cutoff."""

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal, DecimalException
from pathlib import Path

from abc_api.catalog import CATALOG
from abc_api.statistics_engine import ALLOWED_QUALITY, shift_month


def _load_rules():
    rules = json.loads(Path(__file__).with_name("risk_rules.json").read_text("utf-8"))
    for rule in rules:
        if rule["kind"] == "single":
            parameters = rule["parameters"]
            indicator = CATALOG[parameters["indicator_id"]]
            parameters["frequency"] = indicator["frequency"]
            parameters["stale_after_days"] = indicator["stale_after_days"]
    return tuple(rules)


RULES = _load_rules()
GRADES = ("NORMAL", "WATCH", "WARNING", "CRITICAL")
QUALITY_ORDER = ("VALIDATED", "PROVISIONAL", "MISSING", "STALE", "INVALID")


def _current(rows, cutoff):
    selected = {}
    for row in rows:
        observed = row["observation_date"]
        release = row.get("release_at")
        if (
            observed > cutoff.date()
            or row["available_at"] > cutoff
            or (release is not None and release > cutoff)
        ):
            continue
        previous = selected.get(observed)
        if previous is None or (row["available_at"], row["id"]) > (
            previous["available_at"],
            previous["id"],
        ):
            selected[observed] = row
    return selected


def _single(parameters, observations, cutoff):
    code = parameters["indicator_id"]
    current = _current(observations.get(code, []), cutoff)
    metric = parameters["metric"]
    count = parameters["persistence"]
    if metric not in {"level", "pct_change"} or count < 1:
        raise ValueError("Invalid single-rule configuration")
    evidence = {
        **parameters,
        "observation_dates": [],
        "input_revision_ids": [],
        "metric_values": [],
        "point_in_time_verified": False,
    }
    if not current:
        return "UNKNOWN", "MISSING", "NO_AVAILABLE_DATA", evidence

    last = max(current)
    periods = count + (metric == "pct_change")
    dates = [
        last - timedelta(days=lag)
        if parameters["frequency"] == "daily"
        else shift_month(last, -lag)
        for lag in reversed(range(periods))
    ]
    rows = [current[day] for day in dates if day in current]
    evidence["observation_dates"] = [
        row["observation_date"].isoformat() for row in rows
    ]
    evidence["input_revision_ids"] = [row["id"] for row in rows]
    if (cutoff.date() - last).days > parameters["stale_after_days"]:
        return "UNKNOWN", "STALE", "STALE_INPUT", evidence
    if len(rows) != periods:
        return "UNKNOWN", "MISSING", "INCOMPLETE_WINDOW", evidence
    values = []
    for row in rows:
        quality = row["quality"]
        if quality not in ALLOWED_QUALITY:
            return (
                "UNKNOWN",
                quality if quality in QUALITY_ORDER else "INVALID",
                "UNUSABLE_INPUT",
                evidence,
            )
        if row["value"] is None:
            return "UNKNOWN", "MISSING", "UNUSABLE_INPUT", evidence
        try:
            value = Decimal(str(row["value"]))
        except DecimalException:
            return "UNKNOWN", "INVALID", "UNUSABLE_INPUT", evidence
        if not value.is_finite():
            return "UNKNOWN", "INVALID", "UNUSABLE_INPUT", evidence
        values.append(value)
    if metric == "pct_change":
        if any(value <= 0 for value in values[:-1]):
            return "UNKNOWN", "INVALID", "NON_POSITIVE_BASELINE", evidence
        values = [(end - start) * 100 / start for start, end in zip(values, values[1:])]
    evidence["metric_values"] = [str(value) for value in values]
    evidence["point_in_time_verified"] = all(
        row.get("point_in_time_verified", False) for row in rows
    )
    quality = max((row["quality"] for row in rows), key=QUALITY_ORDER.index)
    for grade in reversed(GRADES[1:]):
        if min(values) >= Decimal(str(parameters["thresholds"][grade])):
            return grade, quality, "THRESHOLD_MET", evidence
    return "NORMAL", quality, "BELOW_THRESHOLD", evidence


def _composite(parameters, evaluated):
    if parameters["aggregation"] != "minimum":
        raise ValueError("Unsupported composite aggregation")
    components = [evaluated[rule_id] for rule_id in parameters["components"]]
    evidence = {
        "aggregation": "minimum",
        "components": [
            {key: item[key] for key in ("rule_id", "status", "quality")}
            for item in components
        ],
        "input_revision_ids": sorted(
            {
                revision_id
                for item in components
                for revision_id in item["evidence"]["input_revision_ids"]
            }
        ),
        "point_in_time_verified": all(
            item["evidence"]["point_in_time_verified"] for item in components
        ),
    }
    quality = max((item["quality"] for item in components), key=QUALITY_ORDER.index)
    statuses = [item["status"] for item in components]
    if "UNKNOWN" in statuses:
        return "UNKNOWN", quality, "COMPONENT_UNKNOWN", evidence
    return min(statuses, key=GRADES.index), quality, "COMPONENT_MINIMUM", evidence


def evaluate_rules(observations: dict, as_of: datetime, rules=RULES) -> list[dict]:
    """Return each rule and its exact evidence using only available revisions."""
    if as_of.utcoffset() is None:
        raise ValueError("as_of must include a time zone")
    cutoff = as_of.astimezone(timezone.utc)
    evaluated = {}
    for rule in rules:
        if rule["kind"] == "single":
            result = _single(rule["parameters"], observations, cutoff)
        elif rule["kind"] == "composite":
            result = _composite(rule["parameters"], evaluated)
        else:
            raise ValueError("Invalid rule kind")
        status, quality, reason, evidence = result
        evaluated[rule["rule_id"]] = {
            **rule,
            "status": status,
            "quality": quality,
            "reason": reason,
            "evidence": evidence,
            "urgent_alert_eligible": False,
        }
    return list(evaluated.values())
