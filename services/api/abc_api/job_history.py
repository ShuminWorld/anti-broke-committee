"""Persist safe categories for failed executions after their transactions roll back."""

import logging

import psycopg
from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError


def record_job_failures(job):
    def execution():
        try:
            yield
        except RequestValidationError:
            raise
        except Exception as error:
            if isinstance(error, HTTPException) and error.status_code < 500:
                raise
            try:
                with psycopg.connect(
                    connect_timeout=3, options="-c statement_timeout=2000"
                ) as conn:
                    conn.execute(
                        """INSERT INTO job_failures(job, error_code)
                           VALUES (%s, %s)""",
                        (
                            job,
                            "DATA_STORE_UNAVAILABLE"
                            if isinstance(error, HTTPException)
                            and error.status_code == 503
                            else "EXECUTION_FAILED",
                        ),
                    )
            except psycopg.Error:
                logging.getLogger(__name__).warning(
                    "Could not record failed %s job", job
                )
            raise

    return execution
