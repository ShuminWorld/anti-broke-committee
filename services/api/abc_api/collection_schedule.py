"""Poll each source independently, using persisted fetch history after restarts."""

import argparse
from datetime import timedelta

import psycopg

from abc_api.catalog import CATALOG
from abc_api.ingest import ingest

INTERVAL = {"daily": timedelta(days=1), "monthly": timedelta(days=3)}
FAILURE_DELAY = timedelta(hours=1)


def collect(series, *, force=False, run=ingest):
    with psycopg.connect(connect_timeout=3, autocommit=True) as conn:
        locked = conn.execute(
            "SELECT pg_try_advisory_lock(hashtext(%s))", ("abc.schedule." + series,)
        ).fetchone()[0]
        if not locked:
            return "BUSY"
        if not force:
            latest = conn.execute(
                "SELECT status, now() - retrieved_at FROM source_fetch_runs "
                "WHERE indicator_id=%s ORDER BY retrieved_at DESC, id DESC LIMIT 1",
                (series,),
            ).fetchone()
            if latest:
                delay = (
                    FAILURE_DELAY
                    if latest[0] == "FAILED"
                    else INTERVAL[CATALOG[series]["frequency"]]
                )
                if latest[1] < delay:
                    return "NOT_DUE"
        run(series)
        return "SUCCEEDED"


def poll(stop):
    while not stop.is_set():
        for series in CATALOG:
            if stop.is_set():
                return
            try:
                collect(series)
            except Exception:
                print(f"ABC collection cycle failed for {series}", flush=True)
        stop.wait(60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Collect one indicator immediately")
    parser.add_argument("series", choices=CATALOG)
    result = collect(parser.parse_args().series, force=True)
    print(result)
    raise SystemExit(0 if result == "SUCCEEDED" else 1)
