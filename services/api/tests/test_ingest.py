from datetime import date
from decimal import Decimal
from unittest.mock import patch
from urllib.error import HTTPError

import pytest

from abc_api.ingest import download, parse_csv

TODAY = date(2026, 11, 10)


def test_exact_decimal_missing_and_start():
    rows = parse_csv(
        "observation_date,DFF\n1999-01-01,1\n2000-01-01,3.99\n2000-01-02,.\n2000-01-03,\n",
        "DFF",
        TODAY,
    )
    assert rows == [
        (date(2000, 1, 1), Decimal("3.99"), "PROVISIONAL"),
        (date(2000, 1, 2), None, "MISSING"),
        (date(2000, 1, 3), None, "MISSING"),
    ]


@pytest.mark.parametrize(
    "body",
    [
        "date,DFF\n2000-01-01,1",
        "observation_date,DFF\n2000-01-01,NaN",
        "observation_date,DFF\n2000-01-01,infinity",
        "observation_date,DFF\n2000-01-01,abc",
        "observation_date,DFF\n2000-01-01,1\n2000-01-01,2",
        "observation_date,DFF\n2027-01-01,1",
        "observation_date,DFF\n2000-01-01,1,2",
        "observation_date,DFF\n2000-01-01",
        "observation_date,DFF\n",
        "observation_date,DFF\n2000-01-01,1001",
    ],
)
def test_bad_payload_rejected(body):
    with pytest.raises(ValueError):
        parse_csv(body, "DFF", TODAY)


def test_transient_retry_is_bounded():
    error = HTTPError("https://fred.stlouisfed.org", 503, "unavailable", {}, None)
    with (
        patch("abc_api.ingest.urlopen", side_effect=error) as fetch,
        patch("abc_api.ingest.time.sleep") as sleep,
    ):
        with pytest.raises(HTTPError):
            download("DFF")
    assert fetch.call_count == 3
    assert sleep.call_args_list[0].args == (1,)


def test_permanent_failure_not_retried():
    with patch(
        "abc_api.ingest.urlopen",
        side_effect=HTTPError(
            "https://fred.stlouisfed.org", 403, "forbidden", {}, None
        ),
    ) as fetch:
        with pytest.raises(HTTPError):
            download("DFF")
    assert fetch.call_count == 1
