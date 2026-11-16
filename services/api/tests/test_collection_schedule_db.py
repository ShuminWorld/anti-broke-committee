import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import psycopg
import pytest

from abc_api.collection_schedule import collect
from abc_api.ingest import ingest

pytestmark = pytest.mark.skipif(
    os.getenv("ABC_TEST_DB") != "1", reason="requires isolated PostgreSQL"
)


@pytest.fixture(autouse=True)
def clean_database():
    with psycopg.connect() as conn:
        conn.execute("TRUNCATE observations, source_fetch_runs, indicators CASCADE")


def run_fixture(series):
    ingest(series, lambda _: f"observation_date,{series}\n2020-01-01,1.25\n")


@pytest.mark.parametrize(
    ("series", "hours"),
    [
        ("DFF", 24),
        ("IRSTCI01KRM156N", 72),
        ("IRSTCI01JPM156N", 72),
        ("IR3TIB01CNM156N", 72),
        ("ECBDFR", 24),
        ("DGS10", 24),
        ("NASDAQCOM", 24),
        ("KOSPI", 24),
        ("GOLD_KRW", 24),
    ],
)
def test_periodic_catch_up_and_operator_rerun(series, hours):
    assert collect(series, run=run_fixture) == "SUCCEEDED"
    assert collect(series, run=run_fixture) == "NOT_DUE"
    with psycopg.connect() as conn:
        conn.execute(
            "UPDATE source_fetch_runs SET retrieved_at=now() - %s * interval '1 hour'",
            (hours,),
        )
    assert collect(series, run=run_fixture) == "SUCCEEDED"
    assert collect(series, force=True, run=run_fixture) == "SUCCEEDED"
    with psycopg.connect() as conn:
        assert conn.execute("SELECT count(*) FROM observations").fetchone()[0] == 1


def test_failure_retry_survives_worker_restart():
    with pytest.raises(ValueError):
        collect("DFF", run=lambda series: ingest(series, lambda _: "invalid"))
    assert collect("DFF", run=run_fixture) == "NOT_DUE"
    with psycopg.connect() as conn:
        conn.execute(
            "UPDATE source_fetch_runs SET retrieved_at=now()-interval '1 hour'"
        )
    assert collect("DFF", run=run_fixture) == "SUCCEEDED"


def test_simultaneous_operators_skip_active_collection():
    entered, resume = Event(), Event()

    def slow_run(series):
        entered.set()
        assert resume.wait(10)
        run_fixture(series)

    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(collect, "DFF", run=slow_run)
        try:
            assert entered.wait(10)
            assert collect("DFF", force=True, run=run_fixture) == "BUSY"
        finally:
            resume.set()
        assert first.result() == "SUCCEEDED"
