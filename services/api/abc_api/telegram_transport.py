"""Bounded Telegram Bot API calls with errors safe for persistence and logs."""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class DeliveryError(Exception):
    def __init__(self, code, retry_after=None, uncertain=False):
        super().__init__(code)
        self.code = code
        self.retry_after = retry_after
        self.uncertain = uncertain


class Telegram:
    def __init__(self, token):
        self.token = token

    def call(self, method, body):
        request = Request(
            f"https://api.telegram.org/bot{self.token}/{method}",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urlopen(request, timeout=10) as response:
                payload = json.loads(response.read(1_000_000))
        except HTTPError as error:
            delay = None
            if error.code == 429:
                try:
                    delay = max(
                        1,
                        int(
                            json.loads(error.read(100_000))["parameters"]["retry_after"]
                        ),
                    )
                except ValueError, KeyError, TypeError:
                    delay = 60
            elif error.code >= 500:
                delay = 60
            raise DeliveryError(f"TELEGRAM_HTTP_{error.code}", delay) from None
        except URLError, OSError, ValueError:
            raise DeliveryError("TRANSPORT_UNCERTAIN", uncertain=True) from None
        if not isinstance(payload, dict) or payload.get("ok") is not True:
            raise DeliveryError("TELEGRAM_REJECTED")
        return payload.get("result")

    def updates(self, offset):
        result = self.call(
            "getUpdates",
            {
                "offset": offset,
                "limit": 100,
                "timeout": 0,
                "allowed_updates": ["message"],
            },
        )
        if not isinstance(result, list):
            raise DeliveryError("INVALID_UPDATES")
        return result

    def send(self, chat_id, text):
        result = self.call(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": text,
                "link_preview_options": {"is_disabled": True},
            },
        )
        if not isinstance(result, dict) or not isinstance(
            result.get("message_id"), int
        ):
            raise DeliveryError("INVALID_SEND_RESPONSE", uncertain=True)
        return result["message_id"]
