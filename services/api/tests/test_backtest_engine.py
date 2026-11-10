from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

import pytest

from abc_api.backtest_engine import TARGET, _score, _split, _targets, run_backtest
from abc_api.statistics_engine import shift_month

JAN = date(2001, 1, 1)


def month(i):
    return shift_month(JAN, i)


def end(i):
    return month(i + 1) - timedelta(days=1)


def row(day, value, revision):
    return {
        "observation_date": day,
        "id": revision,
        "quality": "VALIDATED" if value is not None else "MISSING",
        "value": value,
        "available_at": datetime.combine(day, time.min, timezone.utc),
        "release_at": None,
        "point_in_time_verified": True,
    }


def observations():
    result = {"DFF": [], TARGET: []}
    for i in range(-2, 30):
        # Three end-of-month daily values supply the existing M4 level rule.
        for offset in (2, 1, 0):
            day = end(i) - timedelta(days=offset)
            high = i in {1, 2, 6, 7, 12, 17, 18, 19}
            result["DFF"].append(row(day, 5 if high else 3, day.toordinal()))
        # Jan -> Feb is flat. Apr and Oct start distinct qualifying sequences.
        rate = Decimal(2) + sum(
            Decimal("0.25") for increase in (3, 4, 9, 14) if i >= increase
        )
        result[TARGET].append(row(month(i), rate, 1000000 + i))
    return result


def run(data, mode="strict"):
    return run_backtest(data, JAN, end(29), mode, "us-dff-level")


def test_monthly_replay_scores_known_fixture_and_baseline_chronologically():
    result = run(observations())
    assert result["status"] == "OK" and result["point_in_time_verified"]
    train, validation, test = result["splits"]
    assert [split["months"] for split in (train, validation, test)] == [18, 6, 6]
    assert train["eligible_months"] == 15 and train["censored_months"] == 3
    assert (
        train["metrics"]["alerts"]
        == train["metrics"]["events"]
        == train["metrics"]["hits"]
        == 3
    )
    assert train["metrics"]["precision"] == train["metrics"]["recall"] == 1.0
    assert train["metrics"]["mean_lead_months"] == pytest.approx(7 / 3)
    assert train["matches"][0] == {
        "alert_month": month(1).isoformat(),
        "event_month": month(3).isoformat(),
        "lead_months": 2,
    }
    assert train["baseline"]["alerts"] == 5
    assert train["baseline"]["events"] == train["metrics"]["events"]
    # Warning started in the train tail and persisted across the boundary.
    assert validation["metrics"]["alerts"] == 0
    assert test["metrics"]["precision"] is None and test["metrics"]["recall"] is None


@pytest.mark.parametrize("time_field", ["available_at", "release_at"])
def test_strict_cutoff_blocks_late_inputs_retrospective_discloses_vintage(time_field):
    data = observations()
    for r in data["DFF"]:
        r[time_field] = datetime(2025, 1, 1, tzinfo=timezone.utc)
    strict = run(data)
    assert strict["status"] == "UNKNOWN" and not strict["point_in_time_verified"]
    assert not strict["predictor_revision_ids"]
    assert strict["outcome_revision_ids"]
    assert all(
        split["metrics"]["false_alarm_rate"] is None for split in strict["splits"]
    )
    retro = run(data, "retrospective")
    assert retro["status"] == "OK" and not retro["point_in_time_verified"]
    assert retro["splits"][0]["metrics"]["hits"] == 3


def test_strict_inputs_select_latest_eligible_even_if_it_is_missing():
    data = observations()
    original = next(r for r in data["DFF"] if r["observation_date"] == end(1))
    late = dict(
        original,
        id=9000001,
        quality="MISSING",
        value=None,
        available_at=datetime.combine(month(2), time.min, timezone.utc),
    )
    data["DFF"].append(late)
    strict, retro = run(data), run(data, "retrospective")
    assert strict["splits"][0]["metrics"]["mean_lead_months"] == pytest.approx(7 / 3)
    assert original["id"] in strict["predictor_revision_ids"]
    assert late["id"] not in strict["predictor_revision_ids"]
    assert late["id"] in retro["predictor_revision_ids"]
    assert retro["splits"][0]["unknown_months"] == 1


def test_unknown_initial_elevated_and_provisional_data_cannot_create_verified_onset():
    data = observations()
    data["DFF"] = [r for r in data["DFF"] if r["observation_date"] >= month(1)]
    data["DFF"][0]["point_in_time_verified"] = False
    result = run(data)
    assert not result["point_in_time_verified"]
    assert result["splits"][0]["metrics"]["alerts"] == 2
    assert result["splits"][0]["unknown_months"] == 2


def test_unknown_warmup_month_preserves_last_determinate_state():
    data = observations()
    data["DFF"] = [
        r for r in data["DFF"] if not month(-1) <= r["observation_date"] < JAN
    ]
    for r in data["DFF"]:
        if JAN <= r["observation_date"] < month(1):
            r["value"] = 5
    result = run(data)
    assert result["splits"][0]["matches"][0]["alert_month"] == JAN.isoformat()


def test_outcome_revisions_thresholds_unknown_and_consecutive_target_dedup():
    rows = [
        row(month(i), rate, i + 3)
        for i, rate in enumerate(
            ["2", "2", "2.25", "2.50", None, "2.90", "3.20", "3.21"]
        )
    ]
    labels, ids, _ = _targets(rows, [month(i) for i in range(8)])
    assert [labels[month(i)] for i in range(8)] == [
        None,
        False,
        True,
        False,
        None,
        None,
        None,
        False,
    ]
    latest = dict(rows[2], id=99, quality="MISSING", value=None)
    labels, ids, _ = _targets([latest, *rows], [month(2)])
    assert labels[month(2)] is None and latest["id"] in ids and rows[2]["id"] not in ids


def test_redundant_alert_does_not_inflate_false_positive_opportunity_rate():
    opportunities = {
        month(0): [month(3)],
        month(1): [],
        month(2): [month(3)],
        month(3): [month(5)],
    }
    metrics, failures, matches = _score(opportunities, [month(0), month(1), month(2)])
    assert metrics["hits"] == len(matches) == 1
    assert metrics["precision"] == pytest.approx(1 / 3) and metrics["recall"] == 0.5
    assert metrics["false_alarms"] == 2 and metrics["false_positive_opportunities"] == 1
    assert metrics["false_alarm_rate"] == 1 and metrics["mean_lead_months"] == 3
    assert failures[-1] == {"kind": "miss", "month": month(5).isoformat()}


def test_horizons_cannot_cross_split_or_bridge_unknown_outcomes():
    months = [month(i) for i in range(7)]
    signals = dict.fromkeys(months, True)
    labels = dict.fromkeys(months, False)
    labels[month(3)] = None
    labels[month(5)] = True
    split = _split("test", months, signals, labels)
    assert (
        split["eligible_months"],
        split["unknown_months"],
        split["censored_months"],
    ) == (1, 3, 3)
    assert split["metrics"]["events"] == 1 and split["metrics"]["hits"] == 1


@pytest.mark.parametrize("rule_id", ["kr-call-rise", "rates-confirmation"])
def test_selected_rules_and_dependency_provenance(rule_id):
    data = observations()
    if rule_id == "kr-call-rise":
        del data["DFF"]
    result = run_backtest(data, JAN, end(29), "strict", rule_id)
    assert (
        result["status"] == "OK"
        and result["definition"]["rules"][-1]["rule_id"] == rule_id
    )
    assert set(result["input_revision_ids"]) == set(
        result["predictor_revision_ids"]
    ) | set(result["outcome_revision_ids"])


def test_partial_months_and_tiny_periods_have_no_fabricated_scores():
    result = run_backtest(
        {}, JAN + timedelta(days=1), month(1), "strict", "us-dff-level"
    )
    assert result["status"] == "UNKNOWN"
    assert all(
        split["start"] is None and split["months"] == 0 for split in result["splits"]
    )
