import io
import json
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import pytest

from abc_api.notifications import Settings, daily_text, settings, tick
from abc_api.telegram_transport import DeliveryError, Telegram


def test_disabled_requires_no_database_or_network():
    with patch("abc_api.notifications.database", side_effect=AssertionError):
        tick(config=Settings(False, "secret", "123"))
        tick(config=Settings(True, "", "123"))
    assert "secret" not in repr(Settings(True, "secret", "123"))


def test_schedule_and_recipient_configuration():
    with patch.dict("os.environ", {"TELEGRAM_DAILY_TIME": "25:00"}):
        with pytest.raises(ValueError, match="INVALID_DAILY_TIME"):
            settings()
    assert not Settings(True, "token", "-1001").configured


@pytest.mark.parametrize("status,delay", [(429, 123), (500, 60), (403, None)])
def test_transport_http_failure_never_exposes_token(status, delay):
    error = HTTPError(
        "https://secret-token",
        status,
        "secret-token",
        {},
        io.BytesIO(b'{"parameters":{"retry_after":123}}'),
    )
    with patch("abc_api.telegram_transport.urlopen", side_effect=error):
        with pytest.raises(DeliveryError) as caught:
            Telegram("secret-token").send("123", "brief")
    assert caught.value.retry_after == delay
    assert "secret-token" not in str(caught.value)


def test_transport_timeout_is_uncertain_and_plain_send_has_no_parse_mode():
    with patch(
        "abc_api.telegram_transport.urlopen", side_effect=URLError("secret-token")
    ):
        with pytest.raises(DeliveryError) as caught:
            Telegram("secret-token").send("123", "brief")
        assert caught.value.uncertain
    with patch("abc_api.telegram_transport.urlopen") as fetch:
        fetch.return_value.__enter__.return_value.read.return_value = (
            b'{"ok":true,"result":{"message_id":9}}'
        )
        assert Telegram("secret-token").send("123", "<ABC>") == 9
        body = json.loads(fetch.call_args.args[0].data)
        assert body["text"] == "<ABC>" and "parse_mode" not in body


def test_daily_text_suppresses_invalid_values_and_preserves_zero_change():
    entry = {
        "indicator": {
            "country": "US",
            "name": "Test",
            "source_url": "https://example.com",
        },
        "latest": {"value": "999", "observation_date": "2026-01-01"},
        "change": "0",
        "quality": "INVALID",
    }
    report = {
        "report_id": 1,
        "as_of_kst": datetime.now(timezone.utc).isoformat(),
        "snapshot": {"overview": {"items": [entry]}, "risks": {"evaluations": []}},
    }
    text = daily_text(report, Settings(True, "secret", "123"))
    assert "999" not in text and "판정 불가" in text
    entry["quality"] = "PROVISIONAL"
    assert "0%p" in daily_text(report, Settings(True, "secret", "123"))
