import io
import json
from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import pytest

from abc_api.notifications import Settings, daily_caption, fetch_poster, settings, tick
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


def test_photo_upload_preserves_bytes_and_korean_caption():
    caption = daily_caption(19, datetime(2026, 1, 5, 19, tzinfo=timezone.utc))
    png = b"\x89PNG\r\n\x1a\n\x00\xff"
    with patch("abc_api.telegram_transport.urlopen") as fetch:
        fetch.return_value.__enter__.return_value.read.return_value = (
            b'{"ok":true,"result":{"message_id":19}}'
        )
        assert Telegram("fake").send_photo("123", caption, png) == 19
    request = fetch.call_args.args[0]
    assert request.full_url.endswith("/sendPhoto")
    message = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {request.get_header('Content-type')}\r\n\r\n".encode()
        + request.data
    )
    fields = {
        p.get_param("name", header="Content-Disposition"): p
        for p in message.iter_parts()
    }
    assert set(fields) == {"chat_id", "caption", "photo"}
    assert fields["photo"].get_content_type() == "image/png"
    assert fields["photo"].get_filename() == "briefing.png"
    assert fields["photo"].get_payload(decode=True) == png
    assert fields["chat_id"].get_payload(decode=True) == b"123"
    assert (
        fields["caption"].get_payload(decode=True).decode()
        == "파산방지위원회 · 일일 브리핑\n2026-01-06 · 보고서 #19"
    )


@pytest.mark.parametrize(
    "content_type,payload,valid",
    [
        ("image/png", b"\x89PNG\r\n\x1a\n...\x00\x00\x00\x00IEND\xaeB`\x82", True),
        ("image/png", b"\x89PNG\r\n\x1a\n", False),
        ("text/html", b"error", False),
    ],
)
def test_poster_download_validates_response(content_type, payload, valid):
    with patch("abc_api.notifications.urlopen") as get:
        response = get.return_value.__enter__.return_value
        response.headers.get_content_type.return_value = content_type
        response.read.return_value = payload
        if valid:
            assert fetch_poster("http://web:3000/", 7) == payload
        else:
            with pytest.raises(DeliveryError, match="POSTER_INVALID"):
                fetch_poster("http://web:3000/", 7)
        get.assert_called_once_with("http://web:3000/reports/7/poster.png", timeout=25)
