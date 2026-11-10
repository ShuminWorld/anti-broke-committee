import json
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from abc_api.catalog import CATALOG
from abc_api.risk_engine import RULES, _load_rules, evaluate_rules

NOW = datetime(2026, 4, 3, 16, tzinfo=timezone.utc)
KR = "IRSTCI01KRM156N"


def test_rule_snapshot_captures_and_uses_effective_catalog_policy(monkeypatch):
    original = RULES[0]
    monkeypatch.setitem(CATALOG["DFF"], "stale_after_days", 1)
    changed = _load_rules()[0]
    assert original["version"] == changed["version"]
    assert (
        original["parameters"]["stale_after_days"]
        != changed["parameters"]["stale_after_days"]
    )
    cutoff = NOW + timedelta(days=2)
    assert evaluate_rules(inputs(), cutoff, [original])[0]["status"] == "CRITICAL"
    assert evaluate_rules(inputs(), cutoff, [changed])[0]["quality"] == "STALE"

    monkeypatch.setitem(CATALOG["DFF"], "frequency", "monthly")
    monthly = _load_rules()[0]
    assert original["parameters"]["frequency"] != monthly["parameters"]["frequency"]
    assert evaluate_rules(inputs(), NOW, [monthly])[0]["reason"] == "INCOMPLETE_WINDOW"


def row(identifier, day, value):
    return {
        "id": identifier,
        "observation_date": day,
        "value": Decimal(value),
        "quality": "VALIDATED",
        "available_at": NOW,
        "release_at": None,
        "point_in_time_verified": True,
    }


def inputs(us=("6", "6", "6"), kr=("2", "2.2", "2.42")):
    return {
        "DFF": [row(i, date(2026, 4, i), v) for i, v in enumerate(us, 1)],
        KR: [row(i + 10, date(2026, i, 1), v) for i, v in enumerate(kr, 1)],
    }


@pytest.mark.parametrize(
    ("level", "grade"),
    [
        ("3.999", "NORMAL"),
        ("4", "WATCH"),
        ("5", "WARNING"),
        ("6", "CRITICAL"),
    ],
)
def test_grades_are_inclusive_and_composite_requires_both(level, grade):
    us, kr, combo = evaluate_rules(inputs((level,) * 3), NOW)
    assert us["status"] == combo["status"] == grade
    assert kr["status"] == "CRITICAL"
    assert combo["evidence"]["input_revision_ids"] == [1, 2, 3, 11, 12, 13]
    assert combo["evidence"]["point_in_time_verified"]
    for result in (us, kr, combo):
        assert result["validation_status"] == "EXPERIMENTAL"
        assert result["urgent_alert_eligible"] is False
        json.dumps(result, allow_nan=False)


def test_sustained_conditions_apply_to_every_period():
    us, kr, combo = evaluate_rules(inputs(("3.99", "6", "6"), ("2", "3", "3.03")), NOW)
    assert [result["status"] for result in (us, kr, combo)] == ["NORMAL"] * 3
    assert [Decimal(v) for v in kr["evidence"]["metric_values"]] == [50, 1]


@pytest.mark.parametrize("field", ["available_at", "release_at"])
def test_future_revision_not_visible_at_cutoff(field):
    data = inputs()
    revision = dict(data["DFF"][-1], id=40, value=None, quality="MISSING")
    revision[field] = NOW + timedelta(seconds=1)
    data["DFF"].append(revision)
    result = evaluate_rules(data, NOW)[0]
    assert result["status"] == "CRITICAL"
    assert result["evidence"]["input_revision_ids"] == [1, 2, 3]
    result = evaluate_rules(data, NOW + timedelta(seconds=1))[0]
    assert (result["status"], result["quality"]) == ("UNKNOWN", "MISSING")
    assert result["evidence"]["input_revision_ids"] == [1, 2, 40]


def test_gaps_in_persistence_window_propagate_unknown():
    data = inputs()
    data["DFF"].pop(1)
    data[KR].pop(1)
    us, kr, combo = evaluate_rules(data, NOW)
    assert us["reason"] == kr["reason"] == "INCOMPLETE_WINDOW"
    assert combo["reason"] == "COMPONENT_UNKNOWN" and combo["status"] == "UNKNOWN"


def test_freshness_boundary_and_revision_quality():
    data = inputs()
    data["DFF"][1].update(quality="PROVISIONAL", point_in_time_verified=False)
    us, _, combo = evaluate_rules(data, NOW + timedelta(days=10))
    assert us["status"] == "CRITICAL"
    assert us["quality"] == combo["quality"] == "PROVISIONAL"
    assert not combo["evidence"]["point_in_time_verified"]
    us, _, combo = evaluate_rules(data, NOW + timedelta(days=11))
    assert us["reason"] == "STALE_INPUT" and us["quality"] == "STALE"
    assert combo["status"] == "UNKNOWN"


@pytest.mark.parametrize("baseline", ["0", "-1"])
def test_undefined_relative_changes_are_unknown(baseline):
    _, kr, combo = evaluate_rules(inputs(kr=(baseline, "1", "2")), NOW)
    assert kr["reason"] == "NON_POSITIVE_BASELINE"
    assert combo["status"] == "UNKNOWN"


def test_invalid_missing_and_future_observations():
    data = inputs()
    data["DFF"][1]["value"] = Decimal("NaN")
    data[KR] = [row(15, date(2026, 5, 1), "10")]
    us, kr, combo = evaluate_rules(data, NOW)
    assert us["quality"] == combo["quality"] == "INVALID"
    assert kr["reason"] == "NO_AVAILABLE_DATA"
    assert not kr["evidence"]["input_revision_ids"]
    assert all(result["status"] == "UNKNOWN" for result in (us, kr, combo))


def test_configurable_thresholds_and_persistence():
    rule = deepcopy(RULES[0])
    rule["parameters"].update(
        persistence=1, thresholds={"WATCH": 2, "WARNING": 4, "CRITICAL": 8}
    )
    [result] = evaluate_rules(inputs(("9", "9", "4")), NOW, [rule])
    assert result["status"] == "WARNING" and result["evidence"][
        "input_revision_ids"
    ] == [3]
