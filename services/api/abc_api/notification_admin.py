"""Explicit recovery after the recipient has checked an uncertain delivery."""

import argparse
from datetime import datetime, timezone

from abc_api.notifications import database, settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("delivery_id", type=int)
    parser.add_argument("--confirm-not-delivered", action="store_true", required=True)
    args = parser.parse_args()
    config = settings()
    with database() as conn:
        row = conn.execute(
            """UPDATE notification_deliveries SET status='RETRY',
            next_attempt_at=%s,error_code='MANUAL_RETRY'
            WHERE id=%s AND identity=%s AND status='UNKNOWN' AND attempts<5 RETURNING id""",
            (datetime.now(timezone.utc), args.delivery_id, config.identity),
        ).fetchone()
    if row is None:
        raise SystemExit("No eligible uncertain delivery for the configured recipient")
    print(f"Delivery {row['id']} queued for eligibility checks and retry")


if __name__ == "__main__":
    main()
