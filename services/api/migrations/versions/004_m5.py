"""Store historical validation runs independently from live risk events."""

from alembic import op

revision = "004_m5"
down_revision = "003_m4"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE backtest_runs (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
            algorithm_version text NOT NULL,
            parameters jsonb NOT NULL,
            rule_definitions jsonb NOT NULL,
            result jsonb NOT NULL
        )
    """)


def downgrade():
    op.execute("DROP TABLE backtest_runs")
