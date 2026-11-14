"""Evaluate risks periodically, independently of collection and delivery."""

from datetime import timedelta

import psycopg

from abc_api.risks import database, evaluate_locked

EVALUATION_INTERVAL = timedelta(minutes=10)
RETRY_INTERVAL = timedelta(minutes=2)


def run_due():
    with database() as conn:
        locked = conn.execute(
            "SELECT pg_try_advisory_xact_lock(hashtext('abc.risks.evaluate')) AS held"
        ).fetchone()["held"]
        if not locked:
            return "BUSY"
        times = conn.execute("""
            SELECT clock_timestamp() AS now,
                (SELECT max(evaluated_at) FROM risk_runs) AS success,
                (SELECT max(failed_at) FROM job_failures WHERE job='risk') AS failure
        """).fetchone()
        if times["success"] and times["now"] - times["success"] < EVALUATION_INTERVAL:
            return "NOT_DUE"
        if times["failure"] and times["now"] - times["failure"] < RETRY_INTERVAL:
            return "NOT_DUE"
        try:
            # Roll back partial events on failure and retain the lock until its
            # failure record commits. Concurrent workers see the same deadline.
            with conn.transaction():
                evaluate_locked(conn)
        except Exception as error:
            code = (
                "DATA_STORE_UNAVAILABLE"
                if isinstance(error, psycopg.Error)
                else "EXECUTION_FAILED"
            )
            conn.execute(
                "INSERT INTO job_failures(job,error_code) VALUES ('risk',%s)", (code,)
            )
            return "FAILED"
        return "SUCCESS"


def poll(stop):
    while not stop.is_set():
        try:
            if run_due() == "FAILED":
                print("ABC risk evaluation failed", flush=True)
        except psycopg.Error:
            print("ABC risk scheduler database unavailable", flush=True)
        stop.wait(60)
