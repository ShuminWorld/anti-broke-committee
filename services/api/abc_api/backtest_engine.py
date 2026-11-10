"""Replay monthly ABC decisions and score observed episodes in chronological splits."""

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

from abc_api.risk_engine import RULES, evaluate_rules
from abc_api.statistics_engine import ALLOWED_QUALITY, full_months, shift_month

TARGET = "IRSTCI01KRM156N"
INCREASE = Decimal("0.25")
HORIZON = 3


class _SeriesReplay:
    """Advance once through revision availability, retaining the winning revision per day."""

    def __init__(self, rows, mode):
        self.mode = mode
        queue = []
        for row in rows:
            day = datetime.combine(row["observation_date"], time.min, timezone.utc)
            when = day
            if mode == "strict":
                when = max(day, row["available_at"], row.get("release_at") or day)
            else:
                # The explicitly retrospective input is visible at its observation date.
                row = dict(
                    row, available_at=day, release_at=None, point_in_time_verified=False
                )
            queue.append((when, row))
        self.queue = sorted(queue, key=lambda entry: (entry[0], entry[1]["id"]))
        self.position = 0
        self.by_day = {}
        self.last = None

    def window(self, cutoff, parameters):
        while self.position < len(self.queue):
            when, row = self.queue[self.position]
            if when > cutoff:
                break
            self.position += 1
            day = row["observation_date"]
            previous = self.by_day.get(day)
            if previous is None or (row["available_at"], row["id"]) > (
                previous["available_at"],
                previous["id"],
            ):
                self.by_day[day] = row
                self.last = day if self.last is None else max(day, self.last)
        if self.last is None:
            return []
        count = parameters["persistence"] + (parameters["metric"] == "pct_change")
        if parameters["frequency"] == "daily":
            days = [self.last - timedelta(days=i) for i in range(count)]
        else:
            days = [shift_month(self.last, -i) for i in range(count)]
        return [self.by_day[day] for day in days if day in self.by_day]


def _targets(rows, months):
    """Retrospective realized outcome, kept independent of the signal's data cutoff."""
    by_month = {}
    for row in rows:
        month = row["observation_date"]
        if month not in by_month or row["id"] > by_month[month]["id"]:
            by_month[month] = row
    used = set()
    verified = True

    def value(month):
        nonlocal verified
        row = by_month.get(month)
        if row is None:
            return None
        used.add(row["id"])
        verified &= bool(row.get("point_in_time_verified"))
        if row["quality"] not in ALLOWED_QUALITY or row["value"] is None:
            return None
        number = Decimal(str(row["value"]))
        return number if number.is_finite() else None

    def rising(month):
        previous, current = value(shift_month(month, -1)), value(month)
        if previous is None or current is None:
            return None
        return current - previous >= INCREASE

    labels = {}
    for month in months:
        now, before = rising(month), rising(shift_month(month, -1))
        if now is False:
            labels[month] = False
        elif now is None or before is None:
            labels[month] = None
        else:
            labels[month] = not before
    return labels, used, verified


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _score(opportunities, alerts):
    # An event must have at least one observable, assessable forecast opportunity.
    events = {event for future in opportunities.values() for event in future}
    unmatched = set(events)
    matches = []
    failures = []
    for month in alerts:
        candidates = [event for event in opportunities[month] if event in unmatched]
        if candidates:
            target = min(candidates)
            unmatched.remove(target)
            lead = (target.year - month.year) * 12 + target.month - month.month
            matches.append(
                {
                    "alert_month": month.isoformat(),
                    "event_month": target.isoformat(),
                    "lead_months": lead,
                }
            )
        else:
            failures.append({"kind": "false_alarm", "month": month.isoformat()})
    failures.extend(
        {"kind": "miss", "month": month.isoformat()} for month in sorted(unmatched)
    )
    hits = len(matches)
    negatives = sum(not future for future in opportunities.values())
    false_positives = sum(not opportunities[month] for month in alerts)
    return (
        {
            "alerts": len(alerts),
            "events": len(events),
            "hits": hits,
            "false_alarms": len(alerts) - hits,
            "misses": len(unmatched),
            "precision": _ratio(hits, len(alerts)),
            "recall": _ratio(hits, len(events)),
            "negative_opportunities": negatives,
            "false_positive_opportunities": false_positives,
            "false_alarm_rate": _ratio(false_positives, negatives),
            "mean_lead_months": _ratio(
                sum(match["lead_months"] for match in matches), hits
            ),
        },
        failures,
        matches,
    )


def _split(name, months, signals, labels):
    opportunities = {}
    alerts = []
    unknown = 0
    for index, month in enumerate(months[:-HORIZON]):
        future = months[index + 1 : index + HORIZON + 1]
        if signals[month] is None or any(labels[day] is None for day in future):
            unknown += 1
            continue
        opportunities[month] = [day for day in future if labels[day]]
        if signals[month]:
            alerts.append(month)
    metrics, failures, matches = _score(opportunities, alerts)
    calendar_alerts = [day for day in opportunities if day.month in {1, 4, 7, 10}]
    baseline, _, _ = _score(opportunities, calendar_alerts)
    return {
        "name": name,
        "start": months[0].isoformat() if months else None,
        "end": months[-1].isoformat() if months else None,
        "months": len(months),
        "eligible_months": len(opportunities),
        "unknown_months": unknown,
        "censored_months": min(HORIZON, len(months)),
        "metrics": metrics,
        "baseline": baseline,
        "failures": failures,
        "matches": matches,
    }


def run_backtest(
    observations: dict, start: date, end: date, mode: str, rule_id: str
) -> dict:
    if mode not in {"strict", "retrospective"} or start > end:
        raise ValueError("Invalid backtest period or mode")
    definitions = {rule["rule_id"]: rule for rule in RULES}
    rule = definitions[rule_id]
    rules = [definitions[key] for key in rule["parameters"].get("components", [])] + [
        rule
    ]
    parameters = {
        entry["parameters"]["indicator_id"]: entry["parameters"]
        for entry in rules
        if entry["kind"] == "single"
    }
    series = {
        code: _SeriesReplay(observations.get(code, []), mode) for code in parameters
    }
    months = full_months(start, end)
    signals = {}
    ids = set()
    verified = mode == "strict"
    active = None
    # Carry the last determinate state through unknown months and across the requested boundary.
    earliest = min(
        (
            row["observation_date"]
            for code in parameters
            for row in observations.get(code, [])
        ),
        default=start,
    )
    decision_months = (
        full_months(min(start, earliest.replace(day=1)), end) if months else []
    )
    for month in decision_months:
        month_end = shift_month(month, 1) - timedelta(days=1)
        cutoff = datetime.combine(month_end, time.max, timezone.utc)
        windows = {
            code: series[code].window(cutoff, config)
            for code, config in parameters.items()
        }
        decision = evaluate_rules(windows, cutoff, rules)[-1]
        evidence = decision["evidence"]
        ids.update(evidence["input_revision_ids"])
        if evidence["input_revision_ids"]:
            verified &= evidence["point_in_time_verified"]
        if decision["status"] == "UNKNOWN":
            signals[month] = None
        else:
            elevated = decision["status"] in {"WARNING", "CRITICAL"}
            signals[month] = (
                None if elevated and active is None else elevated and not active
            )
            active = elevated
    targets, truth_ids, truth_verified = _targets(observations.get(TARGET, []), months)
    boundary1, boundary2 = len(months) * 3 // 5, len(months) * 4 // 5
    splits = [
        _split("train", months[:boundary1], signals, targets),
        _split("validation", months[boundary1:boundary2], signals, targets),
        _split("test", months[boundary2:], signals, targets),
    ]
    usable = any(part["eligible_months"] for part in splits)
    return {
        "status": "OK" if usable else "UNKNOWN",
        "point_in_time_verified": bool(
            usable and ids and truth_ids and verified and truth_verified
        ),
        "input_revision_ids": sorted(ids | truth_ids),
        "predictor_revision_ids": sorted(ids),
        "outcome_revision_ids": sorted(truth_ids),
        "definition": {
            "rule_id": rule_id,
            "rules": rules,
            "target_indicator_id": TARGET,
            "target_change_pp": str(INCREASE),
            "horizon_months": HORIZON,
            "target_revision_policy": "latest_stored_revision",
            "decision_frequency": "month_end_utc",
            "event_policy": "onset_of_consecutive_qualifying_months",
            "alert_policy": "warning_or_critical_episode_onset",
            "baseline": "calendar_quarter_start",
            "validation_status": "EXPERIMENTAL",
        },
        "splits": splits,
    }
