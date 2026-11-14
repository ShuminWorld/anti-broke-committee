"""Check the local five-economy installation and save a pilot baseline report."""

import csv
import io
import json
import os
import struct
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from zipfile import ZipFile

API = os.getenv("ABC_API_URL", "http://127.0.0.1:8000") + "/api/v1"
WEB = os.getenv("ABC_WEB_URL", "http://127.0.0.1:3000")
COUNTRIES = {"US", "KR", "JP", "CN", "EA"}


def request(url, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    with urlopen(Request(url, data=body, headers={"Content-Type": "application/json"}), timeout=45) as response:
        return response.read()


def main():
    overview = json.loads(request(API + "/overview"))["items"]
    series = {row["indicator"]["country"]: row["indicator"]["id"] for row in overview}
    assert COUNTRIES <= series.keys(), series
    for country in sorted(COUNTRIES):
        code = series[country]
        detail = json.loads(request(f"{API}/series/{code}?limit=1"))
        assert detail["items"] and detail["latest_observation_date"], code
        print(country, code, detail["latest_observation_date"], detail["freshness"])

    # Exercise retrospective monthly alignment across different economic areas.
    result = json.loads(request(API + "/analysis/correlation", {
        "x_id": series["JP"], "y_id": series["EA"], "start": "2010-01-01",
        "end": datetime.now(timezone.utc).date().isoformat(), "mode": "retrospective",
        "transform": "difference",
    }))
    assert result["status"] == "OK" and result["sample_count"] >= 12
    assert not result["point_in_time_verified"]

    report = json.loads(request(API + "/reports", {}))
    report_id = report["report_id"]
    items = report["snapshot"]["overview"]["items"]
    assert {item["indicator"]["country"] for item in items if item["latest"] and
            item["latest"]["value"] is not None} >= COUNTRIES
    prefix = f"{API}/reports/{report_id}/export/"
    saved = json.loads(request(prefix + "json"))
    assert saved["snapshot"] == report["snapshot"]
    rows = list(csv.reader(io.StringIO(request(prefix + "csv").decode("utf-8-sig"))))
    with ZipFile(io.BytesIO(request(prefix + "xlsx"))) as archive:
        sheet = archive.read("xl/worksheets/sheet1.xml").decode()
    for code in series.values():
        assert any(code in cell for row in rows for cell in row) and code in sheet, code
    png = request(f"{WEB}/reports/{report_id}/poster.png")
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and len(png) < 10_000_000
    width, height = struct.unpack(">II", png[16:24])
    assert width + height <= 10000 and max(width, height) <= 20 * min(width, height)
    print(f"Saved correlation #{result['run_id']} ({result['sample_count']} months) and "
          f"report #{report_id}; verified exports and {width}x{height} poster.")


if __name__ == "__main__":
    main()
