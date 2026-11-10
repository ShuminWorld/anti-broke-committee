"""Record rule versions, evaluations and deduplicated event lifecycles."""

from alembic import op

revision = "003_m4"
down_revision = "002_m3"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE risk_rules (
            rule_id text NOT NULL, version text NOT NULL, definition jsonb NOT NULL,
            PRIMARY KEY (rule_id,version)
        );
        CREATE TABLE risk_runs (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            evaluated_at timestamptz NOT NULL
        );
        CREATE TABLE risk_events (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            rule_id text NOT NULL, version text NOT NULL,
            status text NOT NULL CHECK (status IN ('WATCH','WARNING','CRITICAL')),
            peak_status text NOT NULL CHECK (peak_status IN ('WATCH','WARNING','CRITICAL')),
            opened_at timestamptz NOT NULL, last_seen_at timestamptz NOT NULL,
            closed_at timestamptz,
            FOREIGN KEY (rule_id,version) REFERENCES risk_rules(rule_id,version)
        );
        CREATE UNIQUE INDEX risk_events_open ON risk_events(rule_id,version)
            WHERE closed_at IS NULL;
        CREATE TABLE risk_evaluations (
            run_id bigint NOT NULL REFERENCES risk_runs(id),
            rule_id text NOT NULL, version text NOT NULL, position integer NOT NULL,
            result jsonb NOT NULL, event_id bigint REFERENCES risk_events(id),
            action text NOT NULL CHECK (action IN
                ('OPENED','MAINTAINED','ESCALATED','DEESCALATED','RESOLVED','UNKNOWN','NORMAL')),
            PRIMARY KEY (run_id,rule_id,version),
            FOREIGN KEY (rule_id,version) REFERENCES risk_rules(rule_id,version)
        );
        CREATE INDEX risk_evaluations_event ON risk_evaluations(event_id,run_id)
            WHERE action IN ('OPENED','ESCALATED','DEESCALATED','RESOLVED');
    """)


def downgrade():
    op.execute("DROP TABLE risk_evaluations, risk_events, risk_runs, risk_rules;")
