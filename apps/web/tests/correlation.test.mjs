import assert from "node:assert/strict";
import test from "node:test";
import {
  monthlySegments,
  validateParameters,
  coefficient,
} from "../app/correlation/data.ts";

test("monthly plot keeps missing calendar months and undefined rolling values as gaps", () => {
  const rows = [
    { month: "2026-01-01", value: 1 },
    { month: "2026-02-01", value: null },
    { month: "2026-03-01", value: 2 },
    { month: "2026-05-01", value: 3 },
  ];
  assert.deepEqual(
    monthlySegments(rows).map((segment) => segment.length),
    [1, 1, 1],
  );
  assert.deepEqual(
    monthlySegments([
      { month: "2025-12-01", value: 1 },
      { month: "2026-01-01", value: 2 },
    ]).map((segment) => segment.length),
    [2],
  );
});

test("analysis controls reject same series, reversed dates and fractional windows", () => {
  const valid = {
    x_id: "DFF",
    y_id: "IRSTCI01KRM156N",
    start: "2000-01-01",
    end: "2026-11-10",
    mode: "strict",
    transform: "difference",
    window: 12,
    max_lag: 6,
  };
  assert.equal(validateParameters(valid, "2026-11-10"), null);
  assert.match(
    validateParameters({ ...valid, y_id: "DFF" }, "2026-11-10"),
    /서로 다른/,
  );
  assert.match(
    validateParameters({ ...valid, start: "2027-01-01" }, "2026-11-10"),
    /유효한 기간/,
  );
  assert.match(
    validateParameters({ ...valid, window: 3.5 }, "2026-11-10"),
    /3~60/,
  );
  assert.match(
    validateParameters({ ...valid, max_lag: 13 }, "2026-11-10"),
    /0~12/,
  );
  assert.equal(coefficient(null), "판정 불가");
});
