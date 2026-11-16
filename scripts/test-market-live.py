"""Opt-in verification of retained market observations and one saved report."""

import csv
import io
import json
import os
import struct
from urllib.request import Request, urlopen
from zipfile import ZipFile

API = os.getenv("ABC_API_URL", "http://127.0.0.1:8000") + "/api/v1"
WEB = os.getenv("ABC_WEB_URL", "http://127.0.0.1:3000")
EXPECTED = {"DGS10": "percent", "NASDAQCOM": "index", "KOSPI": "index", "GOLD_KRW": "krw_per_gram"}


def read(url, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    with urlopen(Request(url, data=body, headers={"Content-Type": "application/json"}), timeout=45) as response:
        return response.read()


def main():
    overview = json.loads(read(API + "/overview"))["items"]
    by_id = {item["indicator"]["id"]: item for item in overview}
    for code, unit in EXPECTED.items():
        item = by_id[code]
        assert item["indicator"]["unit"] == unit, (code, item["indicator"]["unit"])
        assert item["latest"] and float(item["latest"]["value"]) > 0, code
        detail = json.loads(read(API + "/series/" + code + "?limit=1"))
        assert detail["items"] and detail["latest_observation_date"], code
        print(code, item["latest"]["observation_date"], item["latest"]["value"], unit)
    assert by_id["GOLD_KRW"]["indicator"]["currency"] == "KRW"
    report = json.loads(read(API + "/reports", {}))
    saved = {item["indicator"]["id"]: item for item in report["snapshot"]["overview"]["items"]}
    for code in EXPECTED:
        assert saved[code]["latest"]["value"] == by_id[code]["latest"]["value"], code
    prefix = f"{API}/reports/{report['report_id']}/export/"
    assert json.loads(read(prefix + "json"))["snapshot"] == report["snapshot"]
    rows = list(csv.reader(io.StringIO(read(prefix + "csv").decode("utf-8-sig"))))
    with ZipFile(io.BytesIO(read(prefix + "xlsx"))) as archive:
        sheet = archive.read("xl/worksheets/sheet1.xml").decode()
    for code in EXPECTED:
        assert any(code in cell for row in rows for cell in row) and code in sheet, code
    png = read(f"{WEB}/reports/{report['report_id']}/poster.png")
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and len(png) < 10_000_000
    width, height = struct.unpack(">II", png[16:24])
    assert width + height <= 10000 and max(width, height) <= 20 * min(width, height)
    print(f"Report #{report['report_id']} verified; PNG {width}x{height}, {len(png)} bytes.")


if __name__ == "__main__":
    main()
