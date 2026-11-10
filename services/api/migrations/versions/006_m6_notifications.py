"""Telegram enrollment, durable outbox and bounded delivery attempts."""

from alembic import op

revision = "006_m6_notifications"
down_revision = "005_m6_reports"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE notification_state (
            id boolean PRIMARY KEY DEFAULT true CHECK (id),
            identity text NOT NULL, update_offset bigint NOT NULL DEFAULT 0,
            enrolled boolean NOT NULL DEFAULT false, last_checked_at timestamptz,
            last_error text
        );
        CREATE TABLE notification_deliveries (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            identity text NOT NULL, dedupe_key text NOT NULL, kind text NOT NULL,
            report_id bigint, event_id bigint, severity text,
            body text NOT NULL, status text NOT NULL DEFAULT 'PENDING',
            attempts integer NOT NULL DEFAULT 0, created_at timestamptz NOT NULL,
            next_attempt_at timestamptz NOT NULL, attempted_at timestamptz,
            sent_at timestamptz, error_code text, message_id bigint,
            UNIQUE(identity,dedupe_key),
            CHECK (kind IN ('DAILY','RISK')),
            CHECK (status IN ('PENDING','SENDING','SENT','RETRY','FAILED','UNKNOWN','CANCELLED'))
        );
        CREATE TABLE notification_attempts (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            delivery_id bigint NOT NULL REFERENCES notification_deliveries(id),
            attempted_at timestamptz NOT NULL, status text NOT NULL, error_code text
        );
        CREATE INDEX notification_due ON notification_deliveries(next_attempt_at)
            WHERE status IN ('PENDING','RETRY');
    """)


def downgrade():
    op.execute(
        "DROP TABLE notification_attempts,notification_deliveries,notification_state"
    )
