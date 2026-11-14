"""Retain operational job failures without storing input or exception messages."""

from alembic import op

revision = "007_m7_job_failures"
down_revision = "006_m6_notifications"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE job_failures (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            job text NOT NULL CHECK (job IN ('analysis','risk','backtest','report')),
            failed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            error_code text NOT NULL
        );
        CREATE INDEX job_failure_recent ON job_failures(job, failed_at DESC, id DESC);
    """)


def downgrade():
    op.execute("DROP TABLE job_failures")
