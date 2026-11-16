import json
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from abc_api.ingest import parse_csv


def test_market_values_preserve_large_indices_and_reject_nonfinite():
    for code, value in [
        ("NASDAQCOM", "23000.125"),
        ("KOSPI", "5100.50"),
        ("GOLD_KRW", "166000.123456"),
    ]:
        rows = parse_csv(
            f"observation_date,{code}\n2026-11-13,{value}\n", code, date(2026, 11, 16)
        )
        assert rows[0][1] == Decimal(value)
        with pytest.raises(ValueError):
            parse_csv(
                f"observation_date,{code}\n2026-11-13,NaN\n", code, date(2026, 11, 16)
            )


def test_gold_snapshot_source_date_currency_and_exact_conversion():
    now = datetime(2026, 11, 16, 14, tzinfo=timezone.utc)
    quote = {
        "symbol": "XAU",
        "currency": "KRW",
        "price": "3110347.68",
        "updatedAt": "2026-11-15T21:10:00Z",
    }
    assert parse_csv(json.dumps(quote), "GOLD_KRW", now.date(), now=now) == [
        (date(2026, 11, 15), Decimal("100000.00"), "PROVISIONAL")
    ]
    for change in [
        {"currency": "USD"},
        {"symbol": "XAG"},
        {"price": "-1"},
        {"updatedAt": "2026-11-17T00:00:00Z"},
        {"updatedAt": "2026-11-15T00:00:00"},
    ]:
        with pytest.raises(ValueError):
            parse_csv(json.dumps(quote | change), "GOLD_KRW", now.date(), now=now)


def test_kospi_native_close_uses_seoul_session_cutoff():
    xml = '<protocol><chartdata symbol="KOSPI" timeframe="day"><item data="20261113|1|2|1|5290.53|100" /><item data="20261116|1|2|1|5100.50|200" /></chartdata></protocol>'
    before = datetime(2026, 11, 16, 5, tzinfo=timezone.utc)
    after = datetime(2026, 11, 16, 7, tzinfo=timezone.utc)
    assert len(parse_csv(xml, "KOSPI", before.date(), now=before)) == 1
    assert parse_csv(xml, "KOSPI", after.date(), now=after)[-1][1] == Decimal("5100.50")
    with pytest.raises(ValueError):
        parse_csv(
            xml.replace('symbol="KOSPI"', 'symbol="OTHER"'),
            "KOSPI",
            after.date(),
            now=after,
        )
