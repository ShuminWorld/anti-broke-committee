"""Persist correlation execution parameters and immutable input revision references."""

from alembic import op

revision = "002_m3"
down_revision = "001_m1"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE analysis_runs (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
            algorithm_version text NOT NULL,
            parameters jsonb NOT NULL,
            input_revision_ids jsonb NOT NULL,
            result jsonb NOT NULL
        );
    """)


def downgrade():
    op.execute("DROP TABLE analysis_runs;")
