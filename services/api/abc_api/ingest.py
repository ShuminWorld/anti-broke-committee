"""Manual ingestion of public FRED CSV exports. No historical vintage assertion."""

import argparse
import csv
import hashlib
import io
import json
import time
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import psycopg
from psycopg.types.json import Jsonb

from abc_api.catalog import CATALOG

START = date(2000, 1, 1)
MAX_BYTES = 4_000_000


def parse_csv(
    payload: str, series_id: str, today: date
) -> list[tuple[date, Decimal | None, str]]:
    reader = csv.DictReader(io.StringIO(payload))
    if reader.fieldnames != ["observation_date", series_id]:
        raise ValueError("Unexpected CSV columns")
    rows = []
    seen = set()
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("Malformed CSV row")
        observed = date.fromisoformat(row["observation_date"])
        if CATALOG[series_id]["frequency"] == "monthly" and observed.day != 1:
            raise ValueError("Monthly observation must identify first day of month")
        if observed > today:
            raise ValueError("Future observation")
        if observed in seen:
            raise ValueError("Duplicate observation")
        seen.add(observed)
        raw = row[series_id].strip()
        if raw in ("", "."):
            value, quality = None, "MISSING"
        else:
            try:
                value = Decimal(raw)
            except InvalidOperation as exc:
                raise ValueError("Invalid numeric value") from exc
            if not value.is_finite() or not Decimal("-100") <= value <= Decimal("1000"):
                raise ValueError("Non-finite or implausible interest rate")
            quality = "PROVISIONAL"
        if observed >= START:
            rows.append((observed, value, quality))
    if not rows:
        raise ValueError("No observations in supported interval")
    return rows


def download(series_id: str) -> str:
    if series_id not in CATALOG:
        raise ValueError("Unsupported series")
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd=2000-01-01"
    for attempt in range(3):
        try:
            request = Request(
                url,
                headers={"User-Agent": "Anti-Broke-Committee/0.1 (personal research)"},
            )
            with urlopen(request, timeout=20) as response:
                body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise ValueError("Source response exceeds size limit")
            return body.decode("utf-8-sig")
        except (URLError, TimeoutError) as exc:
            if isinstance(exc, HTTPError) and exc.code not in (429, 500, 502, 503, 504):
                raise
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("Unreachable")


def ingest(series_id: str, fetch=download) -> dict:
    if series_id not in CATALOG:
        raise ValueError("Unsupported series")
    retrieved = datetime.now(timezone.utc)
    payload = None
    try:
        with psycopg.connect(
            connect_timeout=3, options="-c statement_timeout=30000"
        ) as conn:
            # Serialize same-series downloads and writes across processes.
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (series_id,))
            payload = fetch(series_id)
            retrieved = datetime.now(timezone.utc)
            rows = parse_csv(payload, series_id, retrieved.date())
            dates = {row[0] for row in rows}
            existing = conn.execute(
                "SELECT DISTINCT observation_date FROM observations WHERE indicator_id=%s "
                "AND observation_date BETWEEN %s AND %s",
                (series_id, min(dates), max(dates)),
            ).fetchall()
            if any(row[0] not in dates for row in existing):
                raise ValueError(
                    "Source omitted a previously retained interior observation"
                )
            checksum = hashlib.sha256(payload.encode()).hexdigest()
            conn.execute(
                "INSERT INTO indicators (id, metadata) VALUES (%s,%s) "
                "ON CONFLICT (id) DO UPDATE SET metadata=EXCLUDED.metadata",
                (series_id, Jsonb(CATALOG[series_id])),
            )
            run_id = conn.execute(
                "INSERT INTO source_fetch_runs (indicator_id, retrieved_at, status, checksum, raw_response) "
                "VALUES (%s,%s,'SUCCEEDED',%s,%s) RETURNING id",
                (series_id, retrieved, checksum, payload),
            ).fetchone()[0]
            changed = 0
            for observed, value, quality in rows:
                current = conn.execute(
                    "SELECT value,quality FROM observations WHERE indicator_id=%s AND observation_date=%s "
                    "ORDER BY id DESC LIMIT 1",
                    (series_id, observed),
                ).fetchone()
                if current == (value, quality):
                    continue
                conn.execute(
                    "INSERT INTO observations "
                    "(indicator_id,observation_date,value,quality,retrieved_at,available_at,fetch_run_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (series_id, observed, value, quality, retrieved, retrieved, run_id),
                )
                changed += 1
            return {
                "series_id": series_id,
                "run_id": run_id,
                "observations": len(rows),
                "changed": changed,
            }
    except Exception as exc:
        # The failed transaction has rolled back; retain source evidence separately.
        try:
            with psycopg.connect(
                connect_timeout=3, options="-c statement_timeout=30000"
            ) as conn:
                conn.execute(
                    "INSERT INTO source_fetch_runs (indicator_id,retrieved_at,status,error,raw_response) "
                    "VALUES (%s,%s,'FAILED',%s,%s)",
                    (series_id, retrieved, type(exc).__name__, payload),
                )
        except psycopg.Error:
            pass  # The database may be unavailable; retain the original failure.
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", choices=[*CATALOG, "all"])
    args = parser.parse_args()
    for series in CATALOG if args.series == "all" else [args.series]:
        print(json.dumps(ingest(series)))


if __name__ == "__main__":
    main()
