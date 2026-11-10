"""M1 catalog, immutable fetch evidence and observation revision history."""

from alembic import op

revision = "001_m1"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE indicators (
            id text PRIMARY KEY,
            metadata jsonb NOT NULL
        );
        CREATE TABLE source_fetch_runs (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            indicator_id text NOT NULL,
            retrieved_at timestamptz NOT NULL,
            status text NOT NULL CHECK (status IN ('SUCCEEDED','FAILED')),
            checksum text,
            raw_response text,
            error text
        );
        CREATE TABLE observations (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            indicator_id text NOT NULL REFERENCES indicators(id),
            observation_date date NOT NULL,
            value numeric,
            quality text NOT NULL CHECK (quality IN ('PROVISIONAL','MISSING','VALIDATED','INVALID')),
            release_at timestamptz,
            retrieved_at timestamptz NOT NULL,
            available_at timestamptz NOT NULL,
            point_in_time_verified boolean NOT NULL DEFAULT false,
            fetch_run_id bigint NOT NULL REFERENCES source_fetch_runs(id),
            CHECK ((quality = 'MISSING') = (value IS NULL)),
            UNIQUE (indicator_id, observation_date, fetch_run_id)
        );
        CREATE INDEX observations_series_date ON observations(indicator_id,observation_date,id DESC);
    """)


def downgrade():
    op.execute(
        "DROP TABLE observations; DROP TABLE source_fetch_runs; DROP TABLE indicators;"
    )
