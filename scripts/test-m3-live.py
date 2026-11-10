"""Opt-in smoke check against the locally seeded M1 database via HTTP."""
import json
import math
import os
from urllib.request import Request, urlopen

base = os.environ.get("ABC_API_URL", "http://127.0.0.1:8000")
parameters = {
    "x_id": "DFF",
    "y_id": "IRSTCI01KRM156N",
    "start": "2000-01-01",
    "end": "2026-11-10",
    "window": 12,
    "max_lag": 6,
}


def run(mode, transform):
    payload = {**parameters, "mode": mode, "transform": transform}
    request = Request(
        base + "/api/v1/analysis/correlation",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=30) as response:
        assert response.headers["Cache-Control"] == "no-store"
        data = json.load(response)
    assert data["run_id"] > 0
    assert data["parameters"] == payload
    assert not data["point_in_time_verified"]
    assert len(data["pairs"]) == data["sample_count"]
    for result in [data, *data["rolling"], *data["lags"]]:
        for key in ("pearson", "spearman"):
            value = result[key]
            assert value is None or math.isfinite(value) and -1 <= value <= 1
    print(json.dumps({
        key: data[key] for key in (
            "run_id", "status", "sample_count", "used_start", "used_end",
            "pearson", "spearman", "point_in_time_verified"
        )
    }))
    return data


strict = run("strict", "difference")
assert strict["status"] == "UNKNOWN"
assert strict["sample_count"] == 0
assert strict["pearson"] is None
for transformation in ("level", "difference", "pct_change", "zscore"):
    result = run("retrospective", transformation)
    assert result["status"] == "OK"
    assert result["sample_count"] >= 300
    assert result["input_revision_ids"]
    zero_lag = next(item for item in result["lags"] if item["lag"] == 0)
    assert zero_lag["n"] == result["sample_count"]
    assert zero_lag["pearson"] == result["pearson"]
print("M3 seeded live API smoke passed")
