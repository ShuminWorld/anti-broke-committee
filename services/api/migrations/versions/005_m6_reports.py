"""Immutable daily report snapshots with scheduler idempotency."""

from alembic import op

revision = "005_m6_reports"
down_revision = "004_m5"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE reports (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
            as_of timestamptz NOT NULL,
            idempotency_key text UNIQUE,
            document jsonb NOT NULL
        )
    """)


def downgrade():
    op.execute("DROP TABLE reports")
