"""Run inside the ABC worker environment to notify its enrolled recipient."""

from abc_api.notifications import database, settings
from abc_api.telegram_transport import Telegram


def notify():
    config = settings()
    if not config.enabled or not config.configured:
        return False
    with database() as conn:
        state = conn.execute(
            "SELECT identity, enrolled FROM notification_state WHERE id=true"
        ).fetchone()
    if not state or not state["enrolled"] or state["identity"] != config.identity:
        return False
    Telegram(config.token).send(
        config.chat_id, "파산방지위원회 운영 알림 · 데이터베이스 백업에 실패했습니다. 운영 화면에서 상태를 확인하세요."
    )
    return True


if __name__ == "__main__":
    try:
        delivered = notify()
    except Exception:
        delivered = False
    raise SystemExit(0 if delivered else 1)
