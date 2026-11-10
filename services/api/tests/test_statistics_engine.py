import calendar
import math
from datetime import date, datetime, time, timezone
from decimal import Decimal

import pytest

from abc_api.statistics_engine import (
    analyze,
    average_ranks,
    coefficients,
    full_months,
    monthly_values,
    transform_values,
)


def observation(month, value, revision, available=None, **overrides):
    observed = date.fromisoformat(month)
    last = calendar.monthrange(observed.year, observed.month)[1]
    row = {
        "revision_id": revision,
        "observation_date": observed,
        "value": Decimal(str(value)) if value is not None else None,
        "quality": "VALIDATED" if value is not None else "MISSING",
        "available_at": available
        or datetime.combine(observed.replace(day=last), time.max, timezone.utc),
        "release_at": None,
        "point_in_time_verified": True,
    }
    return {**row, **overrides}


def sample(values, first_id=1):
    return [
        observation(f"2024-{index:02}-01", value, first_id + index)
        for index, value in enumerate(values, 1)
    ]


def run(x, y, **overrides):
    options = {
        "x_rows": x,
        "y_rows": y,
        "x_frequency": "monthly",
        "y_frequency": "monthly",
        "start": date(2024, 1, 1),
        "end": date(2024, 6, 30),
        "mode": "strict",
        "transform": "level",
        "window": 3,
        "max_lag": 2,
    }
    return analyze(**(options | overrides))


def test_pearson_hand_calculation_and_spearman_official_tie_fixture():
    result = coefficients(list(zip([1, 2, 3, 4, 5], [5, 6, 7, 8, 7])))
    assert result["pearson"] == pytest.approx(6 / math.sqrt(52), abs=1e-12)
    # scipy.stats.spearmanr documentation's tied-rank example.
    assert result["spearman"] == pytest.approx(0.8207826816681233, abs=1e-12)
    assert average_ranks([5, 6, 7, 8, 7]) == [1, 2, 3.5, 5, 3.5]
    negative = coefficients([(1, 3), (2, 2), (3, 1)])
    assert negative["pearson"] == pytest.approx(-1)
    assert negative["spearman"] == pytest.approx(-1)


def test_constant_and_insufficient_are_unknown_never_zero():
    for pairs, reason in [
        ([], "INSUFFICIENT_PAIRS"),
        ([(1, 2), (2, 3)], "INSUFFICIENT_PAIRS"),
        ([(1, 2), (1, 3), (1, 4)], "CONSTANT_SERIES"),
    ]:
        result = coefficients(pairs)
        assert result["reason"] == reason
        assert result["pearson"] is result["spearman"] is None


def test_only_full_requested_calendar_months():
    assert full_months(date(2024, 1, 2), date(2024, 3, 30)) == [date(2024, 2, 1)]
    assert full_months(date(2024, 2, 1), date(2024, 2, 29)) == [date(2024, 2, 1)]
    assert full_months(date(2024, 2, 1), date(2024, 2, 28)) == []
    assert full_months(date(2023, 12, 1), date(2024, 1, 31)) == [
        date(2023, 12, 1),
        date(2024, 1, 1),
    ]


def test_available_revision_at_month_end_and_release_cutoff():
    original = sample([1, 2, 3, 4])
    revised = observation(
        "2024-01-01",
        99,
        100,
        datetime(2024, 2, 1, tzinfo=timezone.utc),
    )
    strict = run(original + [revised], sample([2, 4, 6, 8], 200))
    assert strict["pairs"][0]["x"] == 1
    assert 100 not in strict["input_revision_ids"]
    assert strict["point_in_time_verified"]
    retro = run(original + [revised], sample([2, 4, 6, 8], 200), mode="retrospective")
    assert retro["pairs"][0]["x"] == 99
    assert not retro["point_in_time_verified"]
    delayed = dict(original[0], release_at=datetime(2024, 2, 1, tzinfo=timezone.utc))
    strict = run([delayed] + original[1:], sample([2, 4, 6, 8], 200))
    assert strict["pairs"][0]["month"] == "2024-02-01"


def test_missing_new_revision_does_not_fall_back_to_old_numeric():
    original = sample([1, 2, 3, 4])
    missing = observation("2024-01-01", None, 100)
    result = run(original + [missing], sample([2, 4, 6, 8], 200))
    assert result["sample_count"] == 3
    assert result["used_start"] == "2024-02-01"
    assert 2 not in result["input_revision_ids"]


def test_current_imports_do_not_become_historical_strict_samples():
    imported = [
        dict(row, available_at=datetime(2026, 11, 10, tzinfo=timezone.utc))
        for row in sample([1, 2, 3, 4])
    ]
    result = run(imported, sample([2, 4, 6, 8], 200))
    assert result["status"] == "UNKNOWN"
    assert result["sample_count"] == 0
    assert not result["point_in_time_verified"]
    result = run(imported, sample([2, 4, 6, 8], 200), mode="retrospective")
    assert result["status"] == "OK"
    assert result["sample_count"] == 4
    assert not result["point_in_time_verified"]


def test_daily_requires_complete_calendar_month_and_true_average():
    rows = [
        observation(
            f"2024-01-{day:02}",
            day,
            day,
            datetime(2024, 1, 31, tzinfo=timezone.utc),
        )
        for day in range(1, 32)
    ]
    values, inputs = monthly_values(rows, "daily", [date(2024, 1, 1)], "strict")
    assert values == {date(2024, 1, 1): 16}
    assert len(inputs) == 31
    values, inputs = monthly_values(rows[:-1], "daily", [date(2024, 1, 1)], "strict")
    assert values == {}
    assert len(inputs) == 30
    rows[10]["value"] = None
    rows[10]["quality"] = "MISSING"
    values, inputs = monthly_values(rows, "daily", [date(2024, 1, 1)], "strict")
    assert values == {}
    assert len(inputs) == 31


@pytest.mark.parametrize("quality", ["INVALID", "STALE", "MISSING"])
def test_unusable_quality_excluded_without_imputation(quality):
    x = sample([1, 2, 3, 4])
    x[1]["quality"] = quality
    result = run(x, sample([2, 4, 6, 8], 200))
    assert [row["month"] for row in result["pairs"]] == [
        "2024-01-01",
        "2024-03-01",
        "2024-04-01",
    ]


def test_invalid_numeric_is_excluded():
    x = sample([1, 2, 3, 4])
    x[1]["value"] = Decimal("NaN")
    assert run(x, sample([2, 4, 6, 8], 200))["sample_count"] == 3


def test_difference_uses_adjacent_month_not_previous_retained_row():
    values = {
        date(2024, 1, 1): 1,
        date(2024, 3, 1): 7,
        date(2024, 4, 1): 9,
    }
    assert transform_values(values, "difference") == {date(2024, 4, 1): 2}
    assert transform_values(values, "pct_change") == {
        date(2024, 4, 1): pytest.approx(200 / 7)
    }
    assert (
        transform_values({date(2024, 1, 1): 0, date(2024, 2, 1): 3}, "pct_change") == {}
    )


def test_expanding_zscore_does_not_use_future_values():
    first = {date(2024, 1, 1): 1, date(2024, 2, 1): 3}
    before = transform_values(first, "zscore")
    after = transform_values(first | {date(2024, 3, 1): 1000}, "zscore")
    assert before[date(2024, 2, 1)] == pytest.approx(1 / math.sqrt(2))
    assert before[date(2024, 2, 1)] == after[date(2024, 2, 1)]
    assert transform_values({date(2024, 1, 1): 3, date(2024, 2, 1): 3}, "zscore") == {}


def test_calendar_lag_sign_and_missing_month_not_compressed():
    x = sample([1, 4, 2, 5, 3])
    y = sample([9, 1, 4, 2, 5, 3], 200)
    result = run(x, y)
    positive = next(item for item in result["lags"] if item["lag"] == 1)
    assert positive["n"] == 5
    assert positive["pearson"] == pytest.approx(1)
    y_without_march = [row for row in y if row["observation_date"].month != 3]
    result = run(x, y_without_march)
    positive = next(item for item in result["lags"] if item["lag"] == 1)
    assert positive["n"] == 4
    assert positive["pearson"] == pytest.approx(1)


def test_rolling_window_does_not_compress_gaps():
    x = sample([1, 2, 3, 4, 5, 6])
    x[2]["value"] = None
    x[2]["quality"] = "MISSING"
    result = run(x, sample([2, 4, 6, 8, 10, 12], 200))
    april = next(item for item in result["rolling"] if item["month"] == "2024-04-01")
    assert april["n"] == 2
    assert april["pearson"] is None
    assert april["reason"] == "INCOMPLETE_WINDOW"
    june = result["rolling"][-1]
    assert june["n"] == 3
    assert june["pearson"] == pytest.approx(1)


def test_provisional_inputs_and_no_pit_flag_are_disclosed():
    x = [
        dict(row, quality="PROVISIONAL", point_in_time_verified=False)
        for row in sample([1, 2, 3, 4])
    ]
    result = run(x, sample([2, 4, 6, 8], 200))
    assert not result["point_in_time_verified"]
    assert any("PROVISIONAL" in message for message in result["warnings"])
    assert result["input_revision_ids"] == [2, 3, 4, 5, 201, 202, 203, 204]


def test_extreme_finite_values_cannot_emit_infinite_outputs():
    extreme = {
        date(2024, 1, 1): 1e308,
        date(2024, 2, 1): -1e308,
        date(2024, 3, 1): 1e308,
    }
    assert transform_values(extreme, "difference") == {}
    assert all(
        math.isfinite(value) for value in transform_values(extreme, "zscore").values()
    )
    rows = [
        observation(
            f"2024-01-{day:02}",
            "1e308",
            day,
            datetime(2024, 1, 31, tzinfo=timezone.utc),
        )
        for day in range(1, 32)
    ]
    values, inputs = monthly_values(rows, "daily", [date(2024, 1, 1)], "strict")
    assert all(math.isfinite(value) for value in values.values())
    assert len(inputs) == 31
